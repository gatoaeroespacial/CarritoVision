"""
control_robot.py - Clases ControladorRobot y RobotSimulado con soporte para modulación de velocidad.

ControladorRobot envuelve la clase Robot ORIGINAL (Robot.py, sin modificar)
y traduce las acciones del algoritmo a sus métodos reales ('w', 'a', 'd', 'x').

Modulación de velocidad según Reto 2:
  - Velocidad Normal (60 km/h): envía 'adelante' ('w') cada 0.5 segundos.
  - Velocidad Reducida (Zona Escolar): envía 'adelante' ('w') cada 2.0 segundos.
"""
import time


class RobotSimulado:
    """Misma interfaz que Robot, pero registra los comandos en memoria e imprime con tiempos."""

    def __init__(self):
        self.historial = []
        self._ultimo = None
        self._t_ultimo = 0.0

    def conectar(self):
        print("[SIMULADO] Robot simulado listo (no se usa Bluetooth).")

    def _reg(self, cmd):
        ahora = time.monotonic()
        dt = ahora - self._t_ultimo if self._t_ultimo else 0.0
        self._t_ultimo = ahora
        self.historial.append((cmd, ahora))
        if cmd != self._ultimo or dt >= 0.35:
            dt_txt = f" (dt: {dt:.2f}s)" if dt > 0 else ""
            print(f"[SIMULADO] comando: {cmd}{dt_txt}")
            self._ultimo = cmd

    def adelante(self): self._reg("w")
    def atras(self): self._reg("s")
    def izquierda(self): self._reg("a")
    def derecha(self): self._reg("d")
    def parar(self): self._reg("x")
    def cerrar(self): print("[SIMULADO] cerrado.")


class ControladorRobot:
    INTERVALO_PARAR = 0.5   # s entre 'x' repetidos mientras está detenido

    def __init__(self, cfg):
        self.cfg = cfg
        if cfg.simulado:
            self.robot = RobotSimulado()
        else:
            from Robot import Robot   # clase original del repositorio
            self.robot = Robot(cfg.mac, cfg.puerto_bt)
        self.conectado = False
        self._ultimo_parar = 0.0
        self._ultimo_adelante = 0.0
        self._ultimo_giro = 0.0
        self._ultima_accion = None
        self._contador_frames = 0

    def conectar(self):
        self.robot.conectar()
        self.conectado = True

    def _traducir(self, accion: str) -> str:
        if getattr(self.cfg, "invertir_giro", False):
            accion = {"izquierda": "derecha", "derecha": "izquierda"}.get(accion, accion)
        return accion

    def ejecutar(self, accion: str, modo_velocidad=None):
        """
        Ejecuta la acción solicitada modulando la frecuencia de envío según el modo de velocidad.

        Args:
            accion: 'adelante', 'izquierda', 'derecha', 'parar'
            modo_velocidad: ModoVelocidad o string ("normal" o "lenta")
        """
        self._contador_frames += 1
        accion_traducida = self._traducir(accion)
        ahora = time.monotonic()

        # Determinar intervalo de velocidad para 'adelante'
        es_lento = False
        if modo_velocidad is not None:
            if hasattr(modo_velocidad, "name"):
                es_lento = (modo_velocidad.name == "LENTA")
            else:
                es_lento = (str(modo_velocidad).lower() in ("lenta", "lento", "zona_escolar"))

        if es_lento:
            intervalo_adelante = getattr(self.cfg, "intervalo_adelante_lento", 2.0)
        else:
            intervalo_adelante = getattr(self.cfg, "intervalo_adelante_normal", 0.5)

        intervalo_giro = getattr(self.cfg, "intervalo_giro", 0.10)

        # --- CASO: PARAR ---
        if accion_traducida == "parar":
            if self._ultima_accion == "parar" and (ahora - self._ultimo_parar < self.INTERVALO_PARAR):
                return
            self._ultimo_parar = ahora
            self.robot.parar()
            self._ultima_accion = "parar"

        # --- CASO: ADELANTE (Con modulación de velocidad) ---
        elif accion_traducida == "adelante":
            cambio_accion = (self._ultima_accion != "adelante")
            tiempo_cumplido = (ahora - self._ultimo_adelante >= intervalo_adelante)

            if cambio_accion or tiempo_cumplido:
                self.robot.adelante()
                self._ultimo_adelante = ahora
                self._ultima_accion = "adelante"

        # --- CASO: GIROS (izquierda / derecha) ---
        elif accion_traducida in ("izquierda", "derecha"):
            cambio_giro = (self._ultima_accion != accion_traducida)
            tiempo_giro = (ahora - self._ultimo_giro >= intervalo_giro)

            if cambio_giro or tiempo_giro:
                if accion_traducida == "izquierda":
                    self.robot.izquierda()
                else:
                    self.robot.derecha()
                self._ultimo_giro = ahora
                self._ultima_accion = accion_traducida

        else:
            raise ValueError(f"Acción desconocida: {accion_traducida}")

    def parar_seguro(self):
        """Intenta detener el robot sin lanzar errores (para usar al salir)."""
        try:
            if self.conectado or getattr(self.cfg, "simulado", False):
                self.robot.parar()
        except Exception:
            pass

    def cerrar(self):
        self.parar_seguro()
