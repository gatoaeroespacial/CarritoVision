"""
test_reto2.py - Pruebas automáticas para el Reto 2:
  - ClasificadorSenales (CNN .keras)
  - Cerebro (Lógica de estados, señales de tráfico y prioridad de PARE)
  - ControladorRobot (Modulación de velocidad por frecuencia de comandos)
"""
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from cerebro import Cerebro, Estado, ModoVelocidad       # noqa: E402
from clasificador_senales import ClasificadorSenales, ResultadoPrediccion  # noqa: E402
from config import Configuracion                         # noqa: E402
from control_robot import ControladorRobot               # noqa: E402
from detector_linea import ResultadoLinea                # noqa: E402
from detector_candidato import DetectorCandidatoSenal   # noqa: E402


class LineaCentrada:
    """Simula una línea perfectamente centrada."""
    visible = True
    error = 0.0
    cx = 320
    cy = 240
    y0 = 100
    contorno = np.array([[[320, 240]]])


class TestClasificadorCNN(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clasificador = ClasificadorSenales(
            ruta_modelo="modelos/MobileNet.keras",
            umbral_confianza=0.50
        )

    def test_modelo_cargado(self):
        self.assertIsNotNone(self.clasificador.modelo)
        self.assertEqual(len(self.clasificador.clases), 4)

    def test_prediccion_con_array_numpy(self):
        # Imagen sintética RGB de 480x640x3
        img_sintetica = np.full((480, 640, 3), 128, dtype=np.uint8)
        resultado = self.clasificador.predecir(img_sintetica)

        self.assertIsInstance(resultado, ResultadoPrediccion)
        self.assertIn(resultado.id_clase, [0, 1, 2, 3])
        self.assertGreaterEqual(resultado.confianza, 0.0)
        self.assertLessEqual(resultado.confianza, 1.0)
        self.assertEqual(len(resultado.probabilidades), 4)
        # Suma de probabilidades debe ser aproximadamente 1.0 (softmax)
        suma_prob = sum(resultado.probabilidades.values())
        self.assertAlmostEqual(suma_prob, 1.0, places=2)

    def test_prediccion_con_archivo_imagen(self):
        import cv2
        ruta_temp = os.path.join(os.path.dirname(__file__), "temp_test_img.jpg")
        try:
            img = np.zeros((224, 224, 3), dtype=np.uint8)
            ok, buf = cv2.imencode(".jpg", img)
            buf.tofile(ruta_temp)

            res = self.clasificador.predecir(ruta_temp)
            self.assertIsInstance(res, ResultadoPrediccion)
        finally:
            if os.path.exists(ruta_temp):
                os.remove(ruta_temp)


class TestDetectorCandidatoCNN(unittest.TestCase):
    def test_no_confunde_linea_negra_con_senal(self):
        cfg = Configuracion()
        detector = DetectorCandidatoSenal(cfg)
        imagen = np.full((640, 480, 3), 205, dtype=np.uint8)
        import cv2
        cv2.line(imagen, (240, 640), (240, 200), (20, 20, 20), 30)
        self.assertFalse(detector.detectar(imagen).visible)

    def test_entrega_recorte_de_senal_coloreada(self):
        cfg = Configuracion()
        detector = DetectorCandidatoSenal(cfg)
        imagen = np.full((640, 480, 3), 205, dtype=np.uint8)
        import cv2
        cv2.rectangle(imagen, (180, 100), (300, 220), (0, 0, 220), -1)
        resultado = detector.detectar(imagen)
        self.assertTrue(resultado.visible)
        self.assertIsNotNone(resultado.recorte)
        self.assertIsNotNone(resultado.bbox)
        self.assertEqual(resultado.recorte.shape, (192, 480, 3))

    def test_usa_el_mismo_roi_de_la_linea(self):
        cfg = Configuracion(roi_inicio=0.30, roi_fin=0.40)
        detector = DetectorCandidatoSenal(cfg)
        imagen = np.full((640, 480, 3), 205, dtype=np.uint8)
        import cv2
        cv2.rectangle(imagen, (180, 60), (300, 170), (0, 0, 220), -1)
        self.assertFalse(detector.detectar(imagen).visible)


class TestCerebroReto2(unittest.TestCase):
    def setUp(self):
        cfg = Configuracion()
        cfg.frames_confirmacion_cnn = 2
        self.cerebro = Cerebro(cfg)
        self.linea = LineaCentrada()

    def test_estado_inicial(self):
        self.assertEqual(self.cerebro.estado, Estado.SIGUIENDO)
        self.assertEqual(self.cerebro.modo_velocidad, ModoVelocidad.NORMAL)

    def test_senal_pare_detiene_robot(self):
        pare = ResultadoPrediccion("PARE", 0, 0.95, {}, es_valida=True)

        # 1er frame: acumulando confirmación
        d1 = self.cerebro.decidir(self.linea, senal_cnn=pare)
        # 2do frame: confirmada
        d2 = self.cerebro.decidir(self.linea, senal_cnn=pare)

        self.assertEqual(self.cerebro.estado, Estado.PARADO)
        self.assertEqual(d2.accion, "parar")
        self.assertIn("PARE", d2.detalle)

    def test_id_numerico_cero_se_interpreta_como_pare(self):
        pare = ResultadoPrediccion(None, 0, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=pare)
        decision = self.cerebro.decidir(self.linea, senal_cnn=pare)
        self.assertEqual(decision.estado, Estado.PARADO)
        self.assertEqual(decision.accion, "parar")

    def test_prioridad_pare_ignora_zona_escolar_y_velocidad60(self):
        pare = ResultadoPrediccion("PARE", 0, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=pare)
        self.cerebro.decidir(self.linea, senal_cnn=pare)
        self.assertEqual(self.cerebro.estado, Estado.PARADO)

        # Ante ZONA ESCOLAR o VELOCIDAD 60, debe seguir PARADO (prioridad de PARE)
        zona = ResultadoPrediccion("ZONA_ESCOLAR", 2, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=zona)
        d_zona = self.cerebro.decidir(self.linea, senal_cnn=zona)
        self.assertEqual(self.cerebro.estado, Estado.PARADO)
        self.assertEqual(d_zona.accion, "parar")

        v60 = ResultadoPrediccion("VELOCIDAD_60", 3, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=v60)
        d_v60 = self.cerebro.decidir(self.linea, senal_cnn=v60)
        self.assertEqual(self.cerebro.estado, Estado.PARADO)
        self.assertEqual(d_v60.accion, "parar")

    def test_siga_reanuda_marcha(self):
        pare = ResultadoPrediccion("PARE", 0, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=pare)
        self.cerebro.decidir(self.linea, senal_cnn=pare)
        self.assertEqual(self.cerebro.estado, Estado.PARADO)

        siga = ResultadoPrediccion("SIGA", 1, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=siga)
        d_siga = self.cerebro.decidir(self.linea, senal_cnn=siga)

        self.assertEqual(self.cerebro.estado, Estado.SIGUIENDO)
        self.assertEqual(d_siga.accion, "adelante")

    def test_cambio_velocidad_zona_escolar_y_60(self):
        zona = ResultadoPrediccion("ZONA_ESCOLAR", 2, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=zona)
        d1 = self.cerebro.decidir(self.linea, senal_cnn=zona)

        self.assertEqual(self.cerebro.modo_velocidad, ModoVelocidad.LENTA)
        self.assertEqual(d1.velocidad, ModoVelocidad.LENTA)

        # Regresar a 60 km/h (velocidad normal)
        v60 = ResultadoPrediccion("VELOCIDAD_60", 3, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=v60)
        d2 = self.cerebro.decidir(self.linea, senal_cnn=v60)

        self.assertEqual(self.cerebro.modo_velocidad, ModoVelocidad.NORMAL)
        self.assertEqual(d2.velocidad, ModoVelocidad.NORMAL)

    def test_60_conserva_velocidad_normal_si_ya_es_normal(self):
        v60 = ResultadoPrediccion("VELOCIDAD_60", 3, 0.95, {}, es_valida=True)
        self.cerebro.decidir(self.linea, senal_cnn=v60)
        decision = self.cerebro.decidir(self.linea, senal_cnn=v60)
        self.assertEqual(self.cerebro.modo_velocidad, ModoVelocidad.NORMAL)
        self.assertEqual(decision.accion, "adelante")
        self.assertIn("velocidad NORMAL conservada", decision.evento)


class TestControladorRobotVelocidad(unittest.TestCase):
    def test_modulacion_frecuencia_adelante(self):
        cfg = Configuracion()
        cfg.simulado = True
        cfg.intervalo_adelante_normal = 0.5
        cfg.intervalo_adelante_lento = 2.0

        controlador = ControladorRobot(cfg)
        controlador.conectar()

        # Enviar adelante normal: primer envío se ejecuta de inmediato
        controlador.ejecutar("adelante", ModoVelocidad.NORMAL)
        comandos_t0 = len(controlador.robot.historial)
        self.assertEqual(comandos_t0, 1)

        # Enviar adelante normal inmediatamente después: NO debe enviar por intervalo de 0.5s
        controlador.ejecutar("adelante", ModoVelocidad.NORMAL)
        self.assertEqual(len(controlador.robot.historial), 1)

        # Cambiar a LENTA (intervalo 2.0s):
        controlador.ejecutar("adelante", ModoVelocidad.LENTA)
        self.assertEqual(len(controlador.robot.historial), 1)


if __name__ == "__main__":
    unittest.main()
