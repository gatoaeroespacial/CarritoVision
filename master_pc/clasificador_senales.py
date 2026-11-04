"""
clasificador_senales.py - Clasificador de señales de tránsito mediante CNN (.keras).

Carga el modelo convolucional entrenado (.keras) de la carpeta modelos/ y clasifica
fotogramas o imágenes en las 4 categorías del Reto 2:
  - 0: PARE
  - 1: SIGA
  - 2: ZONA_ESCOLAR
  - 3: VELOCIDAD_60
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
import sys
from typing import Dict, Optional, Tuple, Union

import cv2
import numpy as np

# Asegurar importación de módulos locales si se ejecuta directamente
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@dataclass
class ResultadoPrediccion:
    """Estructura de datos que almacena el resultado de una predicción de la CNN."""
    clase: Optional[str]                    # Nombre de la señal ("PARE", "SIGA", etc.) o None si es baja confianza
    id_clase: int                           # Índice numérico (0, 1, 2, 3)
    confianza: float                        # Probabilidad máxima (0.0 a 1.0)
    probabilidades: Dict[str, float] = field(default_factory=dict)  # Probabilidad por cada clase
    es_valida: bool = False                 # True si confianza >= umbral
    bbox: Optional[Tuple[int, int, int, int]] = None


class ClasificadorSenales:
    """
    Carga un modelo .keras y realiza inferencia sobre imágenes o fotogramas en memoria.
    """

    CLASES_DEFECTO = {
        0: "PARE",
        1: "SIGA",
        2: "ZONA_ESCOLAR",
        3: "VELOCIDAD_60",
    }

    def __init__(
        self,
        ruta_modelo: Optional[Union[str, Path]] = None,
        clases: Optional[Dict[int, str]] = None,
        umbral_confianza: float = 0.60,
        tamano_entrada: Tuple[int, int] = (224, 224),
    ):
        """
        Args:
            ruta_modelo: Ruta al archivo .keras. Si es None, busca en master_pc/modelos/.
            clases: Diccionario {indice: "NOMBRE_CLASE"}.
            umbral_confianza: Probabilidad mínima para considerar una detección válida.
            tamano_entrada: (alto, ancho) esperado por la red.
        """
        self.clases = dict(clases) if clases is not None else dict(self.CLASES_DEFECTO)
        self.umbral_confianza = float(umbral_confianza)
        self.tamano_entrada = tamano_entrada

        self.ruta_modelo = self._resolver_ruta_modelo(ruta_modelo)
        self.modelo = self._cargar_modelo(self.ruta_modelo)

        # Detectar tamaño de entrada configurado en el modelo
        if hasattr(self.modelo, "input_shape") and self.modelo.input_shape:
            shape = self.modelo.input_shape
            if len(shape) == 4 and shape[1] is not None and shape[2] is not None:
                self.tamano_entrada = (int(shape[1]), int(shape[2]))

    @classmethod
    def _resolver_ruta_modelo(cls, ruta: Optional[Union[str, Path]] = None) -> str:
        """Encuentra la ruta absoluta al modelo .keras."""
        if ruta and os.path.isfile(str(ruta)):
            return os.path.abspath(str(ruta))

        base_dir = os.path.dirname(os.path.abspath(__file__))
        candidatos = []

        if ruta:
            candidatos.extend([
                str(ruta),
                os.path.join(base_dir, str(ruta)),
                os.path.join(base_dir, "modelos", str(ruta)),
                os.path.join("master_pc", "modelos", str(ruta)),
                os.path.join("modelos", str(ruta)),
            ])

        candidatos.extend([
            os.path.join(base_dir, "modelos", "MobileNet.keras"),
            os.path.join("master_pc", "modelos", "MobileNet.keras"),
            os.path.join("modelos", "MobileNet.keras"),
        ])

        for cand in candidatos:
            if os.path.isfile(cand):
                return os.path.abspath(cand)

        # Si no se encontró por nombre, buscar cualquier .keras en carpetas de modelos
        carpetas = [
            os.path.join(base_dir, "modelos"),
            os.path.join("master_pc", "modelos"),
            "modelos",
        ]
        for c in carpetas:
            if os.path.isdir(c):
                for f in os.listdir(c):
                    if f.endswith(".keras"):
                        return os.path.abspath(os.path.join(c, f))

        raise FileNotFoundError(
            f"No se encontró ningún archivo .keras en 'master_pc/modelos/'. "
            f"Rutas verificadas: {candidatos}"
        )

    @staticmethod
    def _cargar_modelo(ruta: str):
        """Carga el modelo de Keras optimizado para inferencia."""
        try:
            import keras
            return keras.models.load_model(ruta, compile=False)
        except Exception as e:
            raise RuntimeError(f"Error al cargar el modelo .keras desde '{ruta}': {e}")

    def preprocesar(self, imagen: Union[str, Path, np.ndarray]) -> np.ndarray:
        """
        Carga y preprocesa una imagen (ruta de archivo o arreglo numpy BGR de OpenCV)
        para la entrada de la CNN.
        
        Returns:
            Arreglo numpy normalizado con forma (1, alto, ancho, 3) y dtype float32.
        """
        if isinstance(imagen, (str, Path)):
            ruta_str = str(imagen)
            if not os.path.isfile(ruta_str):
                raise FileNotFoundError(f"Archivo de imagen no encontrado: {ruta_str}")
            # Cargar de forma compatible con rutas Unicode / tildes en Windows
            try:
                data = np.fromfile(ruta_str, dtype=np.uint8)
                img_bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
            except Exception:
                img_bgr = cv2.imread(ruta_str)
            if img_bgr is None:
                raise ValueError(f"No se pudo cargar o decodificar la imagen: {ruta_str}")
        elif isinstance(imagen, np.ndarray):
            img_bgr = imagen
        else:
            raise TypeError(f"Tipo de imagen no soportado: {type(imagen)}")

        # Conversión de espacio de color a RGB
        if img_bgr.ndim == 2:
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_GRAY2RGB)
        elif img_bgr.ndim == 3 and img_bgr.shape[2] == 3:
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        elif img_bgr.ndim == 3 and img_bgr.shape[2] == 4:
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGRA2RGB)
        else:
            raise ValueError(f"Forma de imagen no soportada: {img_bgr.shape}")

        alto_esp, ancho_esp = self.tamano_entrada
        if (img_rgb.shape[0], img_rgb.shape[1]) != (alto_esp, ancho_esp):
            img_rgb = cv2.resize(img_rgb, (ancho_esp, alto_esp), interpolation=cv2.INTER_AREA)

        # Preprocesamiento MobileNet: escalado a [-1, 1]
        img_float = img_rgb.astype(np.float32)
        img_prep = (img_float / 127.5) - 1.0

        # Agregar dimensión de batch -> (1, alto, ancho, 3)
        return np.expand_dims(img_prep, axis=0)

    def predecir(
        self,
        foto: Union[str, Path, np.ndarray],
        umbral_confianza: Optional[float] = None
    ) -> ResultadoPrediccion:
        """
        Realiza la predicción sobre una foto dada.

        Args:
            foto: Ruta de archivo o arreglo numpy (BGR de OpenCV).
            umbral_confianza: Umbral opcional para esta predicción (usa el de la clase si es None).

        Returns:
            ResultadoPrediccion con la clase, confianza y probabilidades detalladas.
        """
        umbral = self.umbral_confianza if umbral_confianza is None else float(umbral_confianza)
        tensor = self.preprocesar(foto)

        # Inferencia directa en modo evaluación
        salida = self.modelo(tensor, training=False)
        probs = salida.numpy()[0] if hasattr(salida, "numpy") else np.array(salida)[0]

        idx = int(np.argmax(probs))
        confianza = float(probs[idx])

        # Generar diccionario de probabilidades por clase
        dicc_probs = {
            self.clases.get(i, f"clase_{i}"): float(probs[i])
            for i in range(len(probs))
        }

        es_valida = (confianza >= umbral)
        nombre_clase = self.clases.get(idx, f"CLASE_{idx}") if es_valida else None

        return ResultadoPrediccion(
            clase=nombre_clase,
            id_clase=idx,
            confianza=confianza,
            probabilidades=dicc_probs,
            es_valida=es_valida
        )

    @staticmethod
    def sin_deteccion() -> "ResultadoPrediccion":
        """Resultado explícito cuando no se encontró una región de señal."""
        return ResultadoPrediccion(None, -1, 0.0, {}, es_valida=False)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Clasificador de señales de tránsito con CNN (.keras)")
    parser.add_argument("foto", help="Ruta a la foto para predecir")
    parser.add_argument("--modelo", default=None, help="Ruta al archivo .keras (opcional)")
    parser.add_argument("--umbral", type=float, default=0.60, help="Umbral de confianza mínimo (0-1)")
    args = parser.parse_args()

    try:
        clasificador = ClasificadorSenales(ruta_modelo=args.modelo, umbral_confianza=args.umbral)
        print(f"Modelo cargado: {clasificador.ruta_modelo}")
        res = clasificador.predecir(args.foto)

        print("\n================ RESULTADO DE LA PREDICCIÓN ================")
        estado_val = "VÁLIDA" if res.es_valida else "BAJA CONFIANZA (DESCARTADA)"
        print(f"Clase detectada:    {res.clase or 'DESCONOCIDA'} [{estado_val}]")
        print(f"Confianza máxima:   {res.confianza * 100:.2f}%")
        print(f"ID clase:           {res.id_clase}")
        print("Probabilidades por señal:")
        for nom, p in res.probabilidades.items():
            barra = "#" * int(p * 30)
            print(f"  {nom:16s}: {p * 100:6.2f}% | {barra}")
        print("============================================================\n")
    except Exception as err:
        print(f"ERROR: {err}")
        sys.exit(1)
