"""
Genera una copia de un conjunto de imagenes recortada al ROI vertical.

Ejemplo desde la raiz del proyecto:
    uv run python master_pc/herramientas/recortar_roi.py ^
        --entrada CNN/dataset/0 ^
        --salida CNN/dataset_roi/0

Por defecto usa el mismo ROI de la deteccion de linea: 10% a 40% de la
altura de cada imagen.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np


EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def leer_imagen(ruta: Path):
    """Lee imagenes correctamente desde rutas Unicode en Windows."""
    datos = np.fromfile(str(ruta), dtype=np.uint8)
    if datos.size == 0:
        return None
    return cv2.imdecode(datos, cv2.IMREAD_COLOR)


def guardar_imagen(ruta: Path, imagen) -> bool:
    """Guarda imagenes correctamente en rutas Unicode en Windows."""
    extension = ruta.suffix.lower() or ".jpg"
    ok, datos = cv2.imencode(extension, imagen)
    if not ok:
        return False
    datos.tofile(str(ruta))
    return True


def recortar_carpeta(
    entrada: Path,
    salida: Path,
    roi_inicio: float,
    roi_fin: float,
) -> tuple[int, int]:
    entrada = entrada.resolve()
    salida = salida.resolve()

    if not entrada.is_dir():
        raise NotADirectoryError(f"La carpeta de entrada no existe: {entrada}")
    if entrada == salida:
        raise ValueError("La carpeta de salida debe ser diferente a la de entrada.")
    if not 0.0 <= roi_inicio < roi_fin <= 1.0:
        raise ValueError("El ROI debe cumplir 0 <= inicio < fin <= 1.")

    archivos = sorted(
        ruta for ruta in entrada.rglob("*")
        if ruta.is_file() and ruta.suffix.lower() in EXTENSIONES_IMAGEN
    )
    procesadas = 0
    fallidas = 0

    for archivo in archivos:
        imagen = leer_imagen(archivo)
        if imagen is None:
            print(f"[ADVERTENCIA] No se pudo leer: {archivo}")
            fallidas += 1
            continue

        alto = imagen.shape[0]
        y_inicio = int(alto * roi_inicio)
        y_fin = int(alto * roi_fin)
        recorte = imagen[y_inicio:y_fin, :]
        if recorte.size == 0:
            print(f"[ADVERTENCIA] ROI vacio: {archivo}")
            fallidas += 1
            continue

        relativa = archivo.relative_to(entrada)
        destino = salida / relativa
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not guardar_imagen(destino, recorte):
            print(f"[ADVERTENCIA] No se pudo guardar: {destino}")
            fallidas += 1
            continue
        procesadas += 1

    return procesadas, fallidas


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recorta todas las imagenes de una carpeta al ROI vertical."
    )
    parser.add_argument("--entrada", required=True, type=Path,
                        help="carpeta con las imagenes originales")
    parser.add_argument("--salida", required=True, type=Path,
                        help="carpeta donde se guardaran los recortes")
    parser.add_argument("--roi-inicio", type=float, default=0.10,
                        help="inicio del ROI como fraccion de la altura (default: 0.10)")
    parser.add_argument("--roi-fin", type=float, default=0.40,
                        help="fin del ROI como fraccion de la altura (default: 0.40)")
    args = parser.parse_args()

    procesadas, fallidas = recortar_carpeta(
        args.entrada, args.salida, args.roi_inicio, args.roi_fin
    )
    print(f"Recortes generados: {procesadas}")
    print(f"Imagenes con error: {fallidas}")
    return 1 if fallidas else 0


if __name__ == "__main__":
    raise SystemExit(main())
