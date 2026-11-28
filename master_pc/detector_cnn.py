"""
detector_cnn.py - Clasificador de senales de transito usando MobileNet (.keras -> .tflite).

Convierte automaticamente MobileNet.keras a MobileNet.tflite (y lo guarda en
cache junto al .keras) para lograr inferencia en ~12 ms por fotograma en CPU.

Clases del modelo:
  0: PARE
  1: SIGA
  2: PASO PEATONAL
  3: VELOCIDAD 60
"""
from dataclasses import dataclass
import os
import threading
from typing import Optional

import cv2
import numpy as np

CLASES_CNN = {
    0: "PARE",
    1: "SIGA",
    2: "PASO PEATONAL",
    3: "VELOCIDAD 60",
}


@dataclass
class ResultadoCNN:
    clase_id: int
    nombre: str
    confianza: float            # 0.0 a 1.0
    valida: bool = False        # True si confianza >= confianza_min_cnn
    probs: Optional[np.ndarray] = None
    bbox: Optional[tuple] = None  # (x, y, w, h) del recorte ganador si aplica


class DetectorSenalesCNN:
    """Carga MobileNet.keras (via TFLite XNNPACK) y clasifica las 4 senales."""

    def __init__(self, cfg):
        self.cfg = cfg
        ruta_keras = self._resolver_ruta(getattr(cfg, "modelo_cnn", "MobileNet.keras"))
        if not os.path.isfile(ruta_keras):
            raise RuntimeError(f"No se encontro el modelo CNN: {ruta_keras}")

        import tensorflow as tf
        self._preprocess = tf.keras.applications.mobilenet.preprocess_input

        ruta_tflite = os.path.splitext(ruta_keras)[0] + ".tflite"
        if (not os.path.isfile(ruta_tflite)
                or os.path.getmtime(ruta_tflite) < os.path.getmtime(ruta_keras)):
            modelo = tf.keras.models.load_model(ruta_keras)
            conv = tf.lite.TFLiteConverter.from_keras_model(modelo)
            tflite_bytes = conv.convert()
            with open(ruta_tflite, "wb") as f:
                f.write(tflite_bytes)

        self._interp = tf.lite.Interpreter(model_path=ruta_tflite, num_threads=4)
        self._interp.allocate_tensors()
        in_det = self._interp.get_input_details()[0]
        out_det = self._interp.get_output_details()[0]
        self._in_idx = in_det["index"]
        self._out_idx = out_det["index"]

        shape = in_det["shape"]
        self._alto_in = int(shape[1]) if len(shape) > 2 and shape[1] else 224
        self._ancho_in = int(shape[2]) if len(shape) > 2 and shape[2] else 224

        # Calentamiento
        dummy = np.zeros((1, self._alto_in, self._ancho_in, 3), dtype=np.float32)
        self._interp.set_tensor(self._in_idx, dummy)
        self._interp.invoke()

        # Estado para inferencia asincrona opcional
        self._lock = threading.Lock()
        self._interp_lock = threading.Lock()
        self._frame_pendiente: Optional[np.ndarray] = None
        self._ultimo_resultado: Optional[ResultadoCNN] = None
        self._hilo: Optional[threading.Thread] = None
        self._detener = False
        self._evento = threading.Event()

    @staticmethod
    def _resolver_ruta(ruta: str) -> str:
        if os.path.isabs(ruta) or os.path.isfile(ruta):
            return ruta
        base = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base, ruta)

    def _preprocesar(self, frame: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        redim = cv2.resize(rgb, (self._ancho_in, self._alto_in), interpolation=cv2.INTER_AREA)
        x = redim.astype(np.float32)
        x = self._preprocess(x)
        return np.expand_dims(x, axis=0)

    def _tiene_color_senal(self, recorte: np.ndarray) -> bool:
        min_frac = float(getattr(self.cfg, "min_color_senal_cnn", 0.008))
        if min_frac <= 0:
            return True
        hsv = cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV)
        mascara = (hsv[:, :, 1] >= 75) & (hsv[:, :, 2] >= 50)
        return float(np.mean(mascara)) >= min_frac

    def _clasificar_recorte(self, recorte: np.ndarray, bbox: Optional[tuple] = None) -> ResultadoCNN:
        x = self._preprocesar(recorte)
        with self._interp_lock:
            self._interp.set_tensor(self._in_idx, x)
            self._interp.invoke()
            probs = self._interp.get_tensor(self._out_idx)[0].copy()
        clase_id = int(np.argmax(probs))
        confianza = float(probs[clase_id])
        umbral = float(getattr(self.cfg, "confianza_min_cnn", 0.80))
        nombre = CLASES_CNN.get(clase_id, f"CLASE_{clase_id}")
        valida = (confianza >= umbral) and self._tiene_color_senal(recorte)
        return ResultadoCNN(
            clase_id=clase_id,
            nombre=nombre,
            confianza=confianza,
            valida=valida,
            probs=probs,
            bbox=bbox,
        )

    def detectar(self, frame: np.ndarray) -> ResultadoCNN:
        """Clasifica el fotograma completo y recortes de distancia media para detectar senales mas lejos."""
        mejor = self._clasificar_recorte(frame, bbox=None)
        if not getattr(self.cfg, "multiescala_cnn", True):
            return mejor

        alto, ancho = frame.shape[:2]
        lado = int(min(ancho, alto) * 0.58)
        if lado < 64 or ancho < lado or alto < lado:
            return mejor

        y1 = min(int(alto * 0.08), alto - lado)
        xs = (0, (ancho - lado) // 2, ancho - lado)
        for x1 in xs:
            recorte = frame[y1:y1 + lado, x1:x1 + lado]
            cand = self._clasificar_recorte(recorte, bbox=(x1, y1, lado, lado))
            if cand.confianza > mejor.confianza:
                mejor = cand
        return mejor

    def iniciar_asincrono(self):
        if self._hilo is not None and self._hilo.is_alive():
            return
        self._detener = False
        self._hilo = threading.Thread(target=self._bucle_worker, daemon=True)
        self._hilo.start()

    def _bucle_worker(self):
        while not self._detener:
            self._evento.wait(timeout=0.1)
            self._evento.clear()
            with self._lock:
                frame = self._frame_pendiente
                self._frame_pendiente = None
            if frame is None:
                continue
            res = self.detectar(frame)
            with self._lock:
                self._ultimo_resultado = res

    def detectar_asincrono(self, frame: np.ndarray) -> Optional[ResultadoCNN]:
        if self._hilo is None or not self._hilo.is_alive():
            self.iniciar_asincrono()
        with self._lock:
            if self._frame_pendiente is None:
                self._frame_pendiente = frame.copy()
                self._evento.set()
            return self._ultimo_resultado

    def cerrar(self):
        self._detener = True
        self._evento.set()
        if self._hilo is not None and self._hilo.is_alive():
            self._hilo.join(timeout=1.0)
