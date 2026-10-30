"""
detector_formas.py - Detector sencillo de octagonos.

Proceso:
1. Convertir la imagen a escala de grises.
2. Separar figura y fondo con umbral automatico.
3. Encontrar contornos.
4. Aproximar cada contorno con un poligono.
5. Aceptar como octagono el contorno convexo con 8 vertices.
"""
from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np


@dataclass
class Forma:
    nombre: str
    vertices: int
    area: float
    bbox: Tuple[int, int, int, int]
    contorno: np.ndarray


class DetectorFormas:
    def __init__(self, area_minima: float = 500.0):
        self.area_minima = area_minima

    def detectar(self, imagen) -> List[Forma]:
        gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
        _, mascara = cv2.threshold(
            gris, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
        )
        return self.detectar_mascara(mascara)

    def detectar_mascara(self, mascara) -> List[Forma]:
        contornos, _ = cv2.findContours(
            mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        formas = []

        for contorno in contornos:
            area = cv2.contourArea(contorno)
            if area < self.area_minima:
                continue

            perimetro = cv2.arcLength(contorno, True)
            if perimetro == 0:
                continue

            poligono = cv2.approxPolyDP(contorno, 0.04 * perimetro, True)
            (_, _), radio = cv2.minEnclosingCircle(contorno)
            relleno_circulo = area / (np.pi * radio * radio) if radio else 0
            es_octagono = (len(poligono) == 8
                           and cv2.isContourConvex(poligono)
                           and 0.72 <= relleno_circulo <= 0.93)
            if es_octagono:
                formas.append(
                    Forma(
                        nombre="octagono",
                        vertices=len(poligono),
                        area=area,
                        bbox=cv2.boundingRect(contorno),
                        contorno=contorno,
                    )
                )

        return formas
