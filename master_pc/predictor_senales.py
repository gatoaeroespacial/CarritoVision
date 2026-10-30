"""Prediccion de senales con un modelo Keras entrenado."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence, Union

import cv2
import numpy as np


CLASES_POR_DEFECTO = ("pare", "siga", "zona_escolar", "velocidad_60")


@dataclass(frozen=True)
class PrediccionSenal:
    """Resultado de clasificar una imagen."""

    clase: int
    nombre: str
    confianza: float
    intervalo_adelante: float


class PredictorSenales:
    """Carga una red Keras y clasifica fotografias o fotogramas OpenCV.

    El modelo debe devolver una probabilidad por cada una de las cuatro
    clases, en este orden: PARE, SIGA, zona escolar y velocidad 60.
    """

    def __init__(
        self,
        ruta_modelo: Union[str, Path],
        clases: Sequence[str] = CLASES_POR_DEFECTO,
        intervalo_lento: float = 2.0,
        intervalo_rapido: float = 0.5,
        modelo: Optional[Any] = None,
    ):
        if len(clases) != 4:
            raise ValueError("El predictor necesita exactamente cuatro clases.")
        if intervalo_lento <= 0 or intervalo_rapido <= 0:
            raise ValueError("Los intervalos de avance deben ser mayores que cero.")

        self.ruta_modelo = Path(ruta_modelo)
        if modelo is None:
            if not self.ruta_modelo.is_file():
                raise FileNotFoundError(f"No existe el modelo Keras: {self.ruta_modelo}")
            try:
                from tensorflow import keras
            except ImportError as exc:
                raise ImportError(
                    "Para usar un modelo .keras instala las dependencias de TensorFlow."
                ) from exc
            self.modelo = keras.models.load_model(self.ruta_modelo)
        else:
            self.modelo = modelo

        self.clases = tuple(clases)
        self.intervalo_lento = intervalo_lento
        self.intervalo_rapido = intervalo_rapido
        self.alto, self.ancho = self._tamano_entrada()

    def _tamano_entrada(self) -> tuple[int, int]:
        forma = getattr(self.modelo, "input_shape", None)
        if isinstance(forma, list):
            forma = forma[0]
        if not forma or len(forma) != 4 or forma[1] is None or forma[2] is None:
            raise ValueError(
                "El modelo debe tener una entrada de imagen con forma "
                "(lote, alto, ancho, canales)."
            )
        if forma[3] != 3:
            raise ValueError("El modelo debe recibir imagenes RGB de tres canales.")
        return int(forma[1]), int(forma[2])

    def _preparar(self, imagen: np.ndarray) -> np.ndarray:
        if not isinstance(imagen, np.ndarray) or imagen.ndim != 3 or imagen.shape[2] != 3:
            raise ValueError("La imagen debe ser un array BGR de alto x ancho x 3.")
        rgb = cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (self.ancho, self.alto), interpolation=cv2.INTER_AREA)
        return np.asarray(rgb, dtype=np.float32) / 255.0

    def predecir(self, foto: Union[str, Path, np.ndarray]) -> PrediccionSenal:
        """Clasifica una ruta de imagen o un fotograma BGR de OpenCV."""
        if isinstance(foto, (str, Path)):
            imagen = cv2.imread(str(foto))
            if imagen is None:
                raise ValueError(f"No se pudo leer la imagen: {foto}")
        else:
            imagen = foto

        probabilidades = np.asarray(self.modelo.predict(self._preparar(imagen)[None, ...], verbose=0))
        if probabilidades.size != len(self.clases):
            raise ValueError(
                f"El modelo devolvio {probabilidades.size} salidas; "
                f"se esperaban {len(self.clases)}."
            )
        probabilidades = probabilidades.reshape(-1)
        clase = int(np.argmax(probabilidades))
        nombre = self.clases[clase]
        intervalo = self.intervalo_lento if nombre == "zona_escolar" else self.intervalo_rapido
        return PrediccionSenal(clase, nombre, float(probabilidades[clase]), intervalo)
