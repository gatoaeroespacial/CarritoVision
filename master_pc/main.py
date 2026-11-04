"""
main.py - Reto 2: robot seguidor de línea con reconocimiento de señales CNN (PARE, SIGA, ZONA ESCOLAR, VELOCIDAD 60).

Ejemplos (ejecutar desde la raíz del proyecto o desde master_pc):
  uv run python master_pc/main.py --fuente media/prueba.mp4 --simulado                  # video de prueba sin robot
  uv run python master_pc/main.py --fuente http://IP:8080/video --simulado              # celular, sin robot
  uv run python master_pc/main.py --fuente http://IP:8080/video --mac AA:BB:CC:...       # robot real

Teclas: q = salir | ESPACIO = pausa/reanudar (parada manual de seguridad)
"""
import argparse
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cv2

from camara import Camara
from cerebro import Cerebro
from clasificador_senales import ClasificadorSenales
from config import Configuracion
from control_robot import ControladorRobot
from detector_linea import DetectorLinea
from detector_candidato import DetectorCandidatoSenal
from detector_senales import DetectorSenales
from procesamiento_paralelo import ProcesamientoParalelo
from visualizacion import Visualizador


class AplicacionReto:
    def __init__(self, cfg: Configuracion):
        self.cfg = cfg
        self.camara = Camara(cfg.fuente, cfg.ancho, cfg.alto, rotacion=getattr(cfg, "rotacion", 0))
        self.linea = DetectorLinea(cfg)
        self.candidato_senal = DetectorCandidatoSenal(cfg)
        self.cerebro = Cerebro(cfg)
        self.robot = ControladorRobot(cfg)
        self.vista = Visualizador(cfg)

        # Clasificador CNN (Reto 2) o detector geométrico tradicional (Reto 1)
        self.clasificador = None
        self.senales_hsv = None
        if cfg.usar_cnn:
            try:
                self.clasificador = ClasificadorSenales(
                    ruta_modelo=cfg.ruta_modelo,
                    clases=cfg.clases_cnn,
                    umbral_confianza=cfg.umbral_confianza_cnn,
                )
                print(f"[CNN] Modelo cargado con éxito: {self.clasificador.ruta_modelo}")
            except Exception as e:
                print(f"[ADVERTENCIA] No se pudo cargar el modelo CNN ({e}). Se usará detector HSV clásico.")
                self.senales_hsv = DetectorSenales(cfg)
        else:
            self.senales_hsv = DetectorSenales(cfg)

        self.pausado = False
        self._n = 0
        self._t0 = time.monotonic()
        self._fps = 0.0
        self._escritor = None
        self.procesamiento = None

    def _ahora(self) -> float:
        """Reloj de decisión. En video de archivo usa el tiempo del video."""
        if self.camara.es_archivo:
            return self._n / self.camara.fps
        return time.monotonic() - self._t0

    def _guardar(self, img):
        if not self.cfg.guardar_video:
            return
        if self._escritor is None:
            fps = self.camara.fps if self.camara.es_archivo else 10.0
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            self._escritor = cv2.VideoWriter(self.cfg.guardar_video, fourcc, fps,
                                             (img.shape[1], img.shape[0]))
        self._escritor.write(img)

    def ejecutar(self) -> int:
        def _terminar(*_):
            raise KeyboardInterrupt
        try:
            signal.signal(signal.SIGTERM, _terminar)
        except (ValueError, AttributeError):
            pass

        self.camara.iniciar()
        self.robot.conectar()
        self.procesamiento = ProcesamientoParalelo(
            self.linea,
            self.senales_hsv,
            self.clasificador,
            cadencia_cnn=getattr(self.cfg, "cadencia_cnn", 1),
            detector_candidato=self.candidato_senal if self.clasificador is not None else None,
        )
        self.procesamiento.iniciar()
        print("Corriendo. Teclas: 'q' salir, ESPACIO pausa. (Ctrl+C detiene el robot)")
        fallos = 0
        t_prev = time.monotonic()
        codigo = 0
        try:
            while True:
                ok, frame = self.camara.leer()
                if not ok:
                    if self.camara.terminada:
                        print("Fin del video.")
                        break
                    fallos += 1
                    self.robot.ejecutar("parar")
                    print(f"Sin imagen ({fallos}/{self.cfg.max_fallos_camara})")
                    if fallos >= self.cfg.max_fallos_camara:
                        print("Cámara perdida: abortando por seguridad.")
                        codigo = 1
                        break
                    continue
                fallos = 0
                self._n += 1

                # Reto 1 y CNN se procesan en workers independientes.
                self.procesamiento.publicar(frame, self._n)
                resultados = self.procesamiento.esperar(self._n)
                linea = resultados.linea
                senales = resultados.senales
                pred_cnn = resultados.prediccion
                if self.clasificador is not None:
                    decision = self.cerebro.decidir(linea, t=self._ahora(), senal_cnn=pred_cnn)
                else:
                    decision = self.cerebro.decidir(linea, senales=senales, t=self._ahora())

                if decision.evento:
                    print(f"[{self._ahora():6.2f}s] {decision.evento}")

                # 3. Envío de señales al robot con modulación de velocidad
                accion_final = "parar" if self.pausado else decision.accion
                self.robot.ejecutar(accion_final, decision.velocidad)

                ahora = time.monotonic()
                dt = max(ahora - t_prev, 1e-6)
                self._fps = 0.9 * self._fps + 0.1 * (1.0 / dt) if self._fps else 1.0 / dt
                t_prev = ahora

                # 4. Visualización
                if self.cfg.ventana or self.cfg.guardar_video:
                    img = self.vista.dibujar(
                        frame, linea, senales, decision, self._fps, self.pausado, pred_cnn=pred_cnn
                    )
                    self._guardar(img)
                    if self.cfg.ventana:
                        cv2.imshow("Reto 2 - Vision Robot", img)
                        cv2.imshow("Mascara de la linea",
                                   self.vista.mascara_a_bgr(linea, self.cfg.ancho, self.cfg.alto))
                        tecla = cv2.waitKey(1) & 0xFF
                        if tecla == ord("q"):
                            break
                        if tecla == 32:
                            self.pausado = not self.pausado
                            print("PAUSA MANUAL" if self.pausado else "Reanudado")
        except KeyboardInterrupt:
            print("Interrumpido por el usuario.")
        except (OSError, RuntimeError) as e:
            print(f"Error de comunicación con el robot: {e}")
            codigo = 1
        finally:
            if self.procesamiento is not None:
                self.procesamiento.cerrar()
            self.robot.cerrar()
            self.camara.liberar()
            if self._escritor is not None:
                self._escritor.release()
            cv2.destroyAllWindows()
            print(f"Resumen: {self._n} fotogramas | PAREs: {self.cerebro.paradas} | "
                  f"SIGA: {self.cerebro.senales_siga} | Zona Escolar: {self.cerebro.senales_zona_escolar} | "
                  f"Vel 60: {self.cerebro.senales_velocidad_60}")
        return codigo


def leer_argumentos() -> Configuracion:
    c = Configuracion()
    p = argparse.ArgumentParser(description="Reto 2: seguidor de línea y señales con CNN")
    p.add_argument("--fuente", default=c.fuente, help="0, URL del celular o archivo de video (ej. media/prueba.mp4)")
    p.add_argument("--rotacion", type=int, default=c.rotacion, help="0, 90, 180, 270 grados si el video esta acostado")
    p.add_argument("--mac", default=c.mac, help="MAC Bluetooth del mBot")
    p.add_argument("--simulado", action="store_true", help="no usar el robot, solo registrar comandos")
    p.add_argument("--invertir-giro", action="store_true", help="si el robot gira al revés")
    p.add_argument("--linea-clara", action="store_true", help="linea clara sobre piso oscuro")
    p.add_argument("--umbral", type=int, default=c.umbral_linea, help="umbral fijo (0 = Otsu)")
    p.add_argument("--roi", type=float, default=c.roi_inicio, help="inicio vertical del ROI (0-1)")

    # Argumentos CNN (Reto 2)
    p.add_argument("--modelo", default=c.ruta_modelo, help="ruta al archivo .keras")
    p.add_argument("--cadencia-cnn", type=int, default=c.cadencia_cnn,
                   help="inferir CNN cada N fotogramas (mayor valor = más FPS)")
    p.add_argument("--umbral-cnn", type=float, default=c.umbral_confianza_cnn, help="umbral mínimo confianza CNN")
    p.add_argument("--sin-cnn", action="store_true", help="forzar modo tradicional HSV sin CNN")
    p.add_argument("--intervalo-normal", type=float, default=c.intervalo_adelante_normal,
                   help="segundos entre comandos 'w' a velocidad normal")
    p.add_argument("--intervalo-lento", type=float, default=c.intervalo_adelante_lento,
                   help="segundos entre comandos 'w' en Zona Escolar")

    p.add_argument("--sin-ventana", action="store_true", help="sin interfaz gráfica")
    p.add_argument("--guardar-video", default="", help="guardar el video anotado (ej. media/salida.mp4)")
    a = p.parse_args()

    c.fuente, c.rotacion, c.mac, c.simulado = a.fuente, a.rotacion, a.mac, a.simulado
    c.invertir_giro, c.linea_oscura = a.invertir_giro, not a.linea_clara
    c.umbral_linea, c.roi_inicio = a.umbral, a.roi

    c.ruta_modelo = a.modelo
    c.cadencia_cnn = max(1, a.cadencia_cnn)
    c.umbral_confianza_cnn = a.umbral_cnn
    c.usar_cnn = not a.sin_cnn
    c.intervalo_adelante_normal = a.intervalo_normal
    c.intervalo_adelante_lento = a.intervalo_lento

    c.ventana, c.guardar_video = not a.sin_ventana, a.guardar_video
    return c


if __name__ == "__main__":
    try:
        sys.exit(AplicacionReto(leer_argumentos()).ejecutar())
    except RuntimeError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
