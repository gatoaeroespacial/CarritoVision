"""
Preparacion del ROI de senales para la CNN.

La CNN recibe el ROI completo usado por el detector de linea. La mascara de
color solo se usa como compuerta para evitar inferencias sobre piso vacio.
"""
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np


@dataclass
class ResultadoCandidato:
    visible: bool
    recorte: Optional[np.ndarray] = None
    bbox: Optional[Tuple[int, int, int, int]] = None


class DetectorCandidatoSenal:
    def __init__(self, cfg):
        self.cfg = cfg
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))

    def detectar(self, frame) -> ResultadoCandidato:
        alto, ancho = frame.shape[:2]
        # La CNN usa exactamente el mismo ROI espacial que el detector de línea.
        y_inicio = int(alto * self.cfg.roi_inicio)
        y_fin = int(alto * getattr(self.cfg, "roi_fin", 1.0))
        y_inicio = max(0, min(y_inicio, alto - 1))
        y_fin = max(y_inicio + 1, min(y_fin, alto))
        roi = frame[y_inicio:y_fin, :]

        hsv = cv2.cvtColor(cv2.GaussianBlur(roi, (5, 5), 0), cv2.COLOR_BGR2HSV)
        mascara = cv2.inRange(
            hsv,
            np.array((0, self.cfg.cnn_saturacion_minima, self.cfg.cnn_valor_minimo), np.uint8),
            np.array((179, 255, 255), np.uint8),
        )
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, self._kernel)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, self._kernel)

        contornos, _ = cv2.findContours(
            mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        area_roi = float(roi.shape[0] * roi.shape[1])
        candidatos = []
        for contorno in contornos:
            area = cv2.contourArea(contorno)
            if area / area_roi < self.cfg.cnn_area_minima:
                continue
            x, y, w, h = cv2.boundingRect(contorno)
            if w < self.cfg.cnn_lado_minimo or h < self.cfg.cnn_lado_minimo:
                continue
            candidatos.append((area, x, y, w, h))

        if not candidatos:
            return ResultadoCandidato(False)

        # La red recibe todo el ROI, no solo el contorno coloreado.
        # El bbox sirve para visualizar la region que habilito la inferencia.
        _, x, y, w, h = max(candidatos, key=lambda candidato: candidato[0])
        bbox = (0, y_inicio, ancho, y_fin - y_inicio)
        return ResultadoCandidato(True, frame[y_inicio:y_fin, :], bbox)
