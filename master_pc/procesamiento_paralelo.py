"""
Workers de visión para separar Reto 1 de la inferencia CNN.

Cada worker recibe el último fotograma publicado y conserva el resultado
asociado a su número de secuencia. Así el coordinador no procesa dos veces
la imagen y puede combinar resultados del mismo fotograma.
"""
from dataclasses import dataclass
import threading
from typing import Any, Optional


@dataclass
class ResultadoProcesamiento:
    linea: Any
    senales: Any
    prediccion: Any


class ProcesamientoParalelo:
    def __init__(
        self,
        detector_linea,
        detector_senales=None,
        clasificador=None,
        detector_candidato=None,
        cadencia_cnn: int = 1,
        timeout: float = 10.0,
    ):
        self.detector_linea = detector_linea
        self.detector_senales = detector_senales
        self.clasificador = clasificador
        self.detector_candidato = detector_candidato
        self.cadencia_cnn = max(1, int(cadencia_cnn))
        self.timeout = timeout

        self._cond = threading.Condition()
        self._frame = None
        self._secuencia = 0
        self._detener = False
        self._error: Optional[Exception] = None
        self._resultado_linea = None
        self._resultado_senales = None
        self._resultado_cnn = None
        self._secuencia_linea = 0
        self._secuencia_cnn = 0
        self._hilos = []

    def iniciar(self):
        self._crear_worker("reto1", self._procesar_reto1)
        if self.clasificador is not None:
            self._crear_worker("modelo-cnn", self._procesar_cnn)

    def _crear_worker(self, nombre, funcion):
        hilo = threading.Thread(target=funcion, name=nombre, daemon=True)
        self._hilos.append(hilo)
        hilo.start()

    def publicar(self, frame, secuencia: int):
        with self._cond:
            self._frame = frame
            self._secuencia = secuencia
            self._cond.notify_all()

    def esperar(self, secuencia: int) -> ResultadoProcesamiento:
        with self._cond:
            listo = lambda: (
                self._secuencia_linea >= secuencia
                and (self.clasificador is None or self._secuencia_cnn >= secuencia)
            ) or self._error is not None
            if not self._cond.wait_for(listo, timeout=self.timeout):
                raise TimeoutError(
                    f"Los workers no procesaron el fotograma {secuencia} "
                    f"dentro de {self.timeout:.1f} segundos."
                )
            self._elevar_error()
            return ResultadoProcesamiento(
                self._resultado_linea,
                self._resultado_senales,
                self._resultado_cnn,
            )

    def cerrar(self):
        with self._cond:
            self._detener = True
            self._cond.notify_all()
        for hilo in self._hilos:
            hilo.join(timeout=2.0)
        self._hilos.clear()

    def _esperar_fotograma(self, ultimo: int):
        with self._cond:
            self._cond.wait_for(
                lambda: self._detener or self._secuencia > ultimo,
            )
            if self._detener:
                return None
            return self._secuencia, self._frame

    def _procesar_reto1(self):
        ultimo = 0
        try:
            while True:
                trabajo = self._esperar_fotograma(ultimo)
                if trabajo is None:
                    return
                secuencia, frame = trabajo
                linea = self.detector_linea.detectar(frame)
                senales = self.detector_senales.detectar(frame) if self.detector_senales else None
                with self._cond:
                    self._resultado_linea = linea
                    self._resultado_senales = senales
                    self._secuencia_linea = secuencia
                    self._cond.notify_all()
                ultimo = secuencia
        except Exception as error:
            self._registrar_error(error)

    def _procesar_cnn(self):
        ultimo = 0
        try:
            while True:
                trabajo = self._esperar_fotograma(ultimo)
                if trabajo is None:
                    return
                secuencia, frame = trabajo
                if secuencia % self.cadencia_cnn == 0 or self._resultado_cnn is None:
                    if self.detector_candidato is None:
                        prediccion = self.clasificador.predecir(frame)
                    else:
                        candidato = self.detector_candidato.detectar(frame)
                        if candidato.visible:
                            prediccion = self.clasificador.predecir(candidato.recorte)
                            prediccion.bbox = candidato.bbox
                        else:
                            prediccion = self.clasificador.sin_deteccion()
                    with self._cond:
                        self._resultado_cnn = prediccion
                with self._cond:
                    self._secuencia_cnn = secuencia
                    self._cond.notify_all()
                ultimo = secuencia
        except Exception as error:
            self._registrar_error(error)

    def _registrar_error(self, error: Exception):
        with self._cond:
            self._error = error
            self._detener = True
            self._cond.notify_all()

    def _elevar_error(self):
        if self._error is not None:
            raise RuntimeError("Falló un worker de procesamiento de visión.") from self._error
