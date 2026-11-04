import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from procesamiento_paralelo import ProcesamientoParalelo
from clasificador_senales import ResultadoPrediccion


class DetectorLineaFalso:
    def detectar(self, frame):
        time.sleep(0.005)
        return ("linea", int(frame[0, 0, 0]))


class DetectorSenalesFalso:
    def detectar(self, frame):
        return ("senales", int(frame[0, 0, 0]))


class ClasificadorFalso:
    def predecir(self, frame):
        time.sleep(0.005)
        return ("cnn", int(frame[0, 0, 0]))


class DetectorCandidatoFalso:
    def detectar(self, frame):
        class Candidato:
            visible = True
            recorte = frame[0:1, 0:1]
            bbox = (1, 2, 3, 4)
        return Candidato()


class PruebasProcesamientoParalelo(unittest.TestCase):
    def test_workers_entregan_resultados_del_mismo_fotograma(self):
        procesamiento = ProcesamientoParalelo(
            DetectorLineaFalso(),
            DetectorSenalesFalso(),
            ClasificadorFalso(),
        )
        procesamiento.iniciar()
        try:
            frame = np.full((2, 2, 3), 7, dtype=np.uint8)
            procesamiento.publicar(frame, 1)
            resultado = procesamiento.esperar(1)
            self.assertEqual(resultado.linea, ("linea", 7))
            self.assertEqual(resultado.senales, ("senales", 7))
            self.assertEqual(resultado.prediccion, ("cnn", 7))
        finally:
            procesamiento.cerrar()

    def test_error_de_worker_se_hace_explicito(self):
        class DetectorConError:
            def detectar(self, frame):
                raise ValueError("error de prueba")

        procesamiento = ProcesamientoParalelo(DetectorConError(), timeout=1)
        procesamiento.iniciar()
        try:
            procesamiento.publicar(np.zeros((1, 1, 3), dtype=np.uint8), 1)
            with self.assertRaises(RuntimeError):
                procesamiento.esperar(1)
        finally:
            procesamiento.cerrar()

    def test_cnn_recibe_el_recorte_de_la_senal(self):
        class Clasificador:
            def predecir(self, frame):
                return ResultadoPrediccion("SIGA", 1, 0.9, {})

        procesamiento = ProcesamientoParalelo(
            DetectorLineaFalso(),
            clasificador=Clasificador(),
            detector_candidato=DetectorCandidatoFalso(),
        )
        procesamiento.iniciar()
        try:
            procesamiento.publicar(np.full((4, 4, 3), 7, dtype=np.uint8), 1)
            resultado = procesamiento.esperar(1)
            self.assertEqual(resultado.prediccion.bbox, (1, 2, 3, 4))
        finally:
            procesamiento.cerrar()


if __name__ == "__main__":
    unittest.main()
