"""
cerebro.py - Clase Cerebro: toma las decisiones para Reto 1 y Reto 2.

Recibe lo que "ve" el robot (línea + señales tradicionales o predicción CNN)
y devuelve UNA decisión completa con:
  - accion: 'adelante' | 'izquierda' | 'derecha' | 'parar'
  - estado: SIGUIENDO | PARADO
  - velocidad: NORMAL | LENTA (modulación de velocidad según señales de tráfico)
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Estado(Enum):
    SIGUIENDO = "SIGUIENDO"
    PARADO = "PARADO (PARE)"


class ModoVelocidad(Enum):
    NORMAL = "NORMAL (60 km/h)"
    LENTA = "LENTA (Zona Escolar)"


@dataclass
class Decision:
    accion: str
    estado: Estado
    velocidad: ModoVelocidad = ModoVelocidad.NORMAL
    evento: Optional[str] = None          # texto cuando ocurre algo notable
    detalle: str = ""                     # motivo de la accion (para el HUD)
    senal_detectada: Optional[str] = None # nombre de la señal activa


class Cerebro:
    CLASES_CNN = {
        0: "PARE",
        1: "SIGA",
        2: "ZONA_ESCOLAR",
        3: "VELOCIDAD_60",
    }

    def __init__(self, cfg):
        self.cfg = cfg
        self.estado = Estado.SIGUIENDO
        self.modo_velocidad = ModoVelocidad.NORMAL

        # Control y debounce de señales CNN (Reto 2)
        self.frames_confirmacion_cnn = getattr(cfg, "frames_confirmacion_cnn", 2)
        self._conteo_cnn = {}
        self._ultima_senal_confirmada = None

        # Variables Reto 1 (señales HSV tradicionales)
        self._t_parada = 0.0
        self._c_rojo = 0
        self._c_verde = 0
        self._verde_activo = False
        self._rojo_ignorado = False
        self._t_ignorar = 0.0
        self._sin_rojo = 0

        # Seguimiento de línea
        self._perdida = 0
        self._ultimo_error = 0.0
        self._alternar = False

        # Métricas de conteo
        self.paradas = 0
        self.senales_siga = 0
        self.senales_zona_escolar = 0
        self.senales_velocidad_60 = 0

    # ------------------------------------------------------------------
    def decidir(
        self,
        linea,
        senales=None,
        t: float = 0.0,
        senal_cnn=None,
    ) -> Decision:
        """
        Determina la acción del robot.
        Soporta señales predichas por la CNN (Reto 2) o señales HSV (Reto 1).
        """
        evento = None

        # ==============================================================
        # 1. Procesamiento de Señal CNN (Reto 2)
        # ==============================================================
        if senal_cnn is not None:
            nombre_pred = self._normalizar_senal_cnn(senal_cnn)
            es_valida = getattr(senal_cnn, "es_valida", True) if hasattr(senal_cnn, "es_valida") else bool(nombre_pred)

            senal_actual = nombre_pred if (es_valida and nombre_pred) else None

            # Debouncing: conteo de fotogramas consecutivos de la misma señal
            for k in list(self._conteo_cnn.keys()):
                if k != senal_actual:
                    self._conteo_cnn[k] = max(0, self._conteo_cnn[k] - 1)

            if senal_actual:
                self._conteo_cnn[senal_actual] = self._conteo_cnn.get(senal_actual, 0) + 1
                conteo = self._conteo_cnn[senal_actual]
            else:
                conteo = 0

            # Actuar ante señal si alcanza la confirmación
            if senal_actual and conteo >= self.frames_confirmacion_cnn:
                if senal_actual != self._ultima_senal_confirmada:
                    self._ultima_senal_confirmada = senal_actual

                    # --- SEÑAL PARE ---
                    if senal_actual == "PARE":
                        if self.estado is not Estado.PARADO:
                            self.estado = Estado.PARADO
                            self.paradas += 1
                            evento = "SEÑAL PARE detectada (CNN): detenido hasta detectar SIGA"

                    # --- SEÑAL SIGA ---
                    elif senal_actual == "SIGA":
                        if self.estado is Estado.PARADO:
                            self.estado = Estado.SIGUIENDO
                            self.senales_siga += 1
                            evento = "SEÑAL SIGA detectada (CNN): reanudando marcha"
                        else:
                            self.senales_siga += 1
                            evento = "SEÑAL SIGA detectada (CNN): continuando marcha"

                    # --- SEÑAL ZONA ESCOLAR (Velocidad reducida) ---
                    elif senal_actual == "ZONA_ESCOLAR":
                        # Prioridad de PARE: ZONA ESCOLAR NO debe reanudar la marcha si está en PARE
                        if self.estado is Estado.SIGUIENDO:
                            if self.modo_velocidad is not ModoVelocidad.LENTA:
                                self.modo_velocidad = ModoVelocidad.LENTA
                                self.senales_zona_escolar += 1
                                evento = "SEÑAL ZONA ESCOLAR detectada (CNN): reduciendo velocidad a LENTA (2.0s)"

                    # --- SEÑAL VELOCIDAD DE 60 km/h (Velocidad normal) ---
                    elif senal_actual in ("VELOCIDAD_60", "VELOCIDAD 60", "60"):
                        # Prioridad de PARE: VELOCIDAD 60 NO debe reanudar la marcha si está en PARE
                        if self.estado is Estado.SIGUIENDO:
                            if self.modo_velocidad is not ModoVelocidad.NORMAL:
                                self.modo_velocidad = ModoVelocidad.NORMAL
                                self.senales_velocidad_60 += 1
                                evento = "SEÑAL VELOCIDAD 60 detectada (CNN): aumentando a velocidad NORMAL (0.5s)"
                            else:
                                evento = "SEÑAL VELOCIDAD 60 detectada (CNN): velocidad NORMAL conservada"

            if self.estado is Estado.PARADO:
                return Decision(
                    accion="parar",
                    estado=self.estado,
                    velocidad=self.modo_velocidad,
                    evento=evento,
                    detalle="PARE: detenido esperando SIGA",
                    senal_detectada="PARE"
                )

            # Si está siguiendo, evalúa la línea y envía la velocidad actual
            accion, detalle = self._seguir_linea(linea)
            return Decision(
                accion=accion,
                estado=self.estado,
                velocidad=self.modo_velocidad,
                evento=evento,
                detalle=f"{detalle} [{self.modo_velocidad.value}]",
                senal_detectada=self._ultima_senal_confirmada
            )

        # ==============================================================
        # 2. Modo Clásico por HSV (Reto 1, para retrocompatibilidad)
        # ==============================================================
        rojo = senales.get("rojo") if senales else None
        verde = senales.get("verde") if senales else None

        if self._rojo_ignorado:
            self._sin_rojo = 0 if rojo is not None else self._sin_rojo + 1
            if (self._sin_rojo >= self.cfg.frames_rearme
                    or t - self._t_ignorar >= self.cfg.max_ignorar_rojo):
                self._rojo_ignorado = False
                self._c_rojo = 0

        tope = 2 * self.cfg.frames_confirmacion
        rojo_grande = rojo is not None and rojo.area_rel >= self.cfg.area_min_senal
        verde_grande = verde is not None and verde.area_rel >= self.cfg.area_min_senal
        if self._rojo_ignorado:
            self._c_rojo = 0
        else:
            self._c_rojo = min(tope, self._c_rojo + 1) if rojo_grande else max(0, self._c_rojo - 1)
        self._c_verde = min(tope, self._c_verde + 1) if verde_grande else max(0, self._c_verde - 1)

        # Estado PARADO en Reto 1 (por tiempo)
        if self.estado is Estado.PARADO:
            restante = self.cfg.tiempo_pare - (t - self._t_parada)
            if restante > 0:
                return Decision("parar", self.estado, self.modo_velocidad, None, f"PARE: faltan {restante:.1f}s")
            self.estado = Estado.SIGUIENDO
            self._rojo_ignorado = True
            self._t_ignorar = t
            self._sin_rojo = 0
            self._c_rojo = 0
            evento = "Tiempo de PARE cumplido: reanudando"

        if rojo_grande and self._c_rojo >= self.cfg.frames_confirmacion and not self._rojo_ignorado:
            self.estado = Estado.PARADO
            self._t_parada = t
            self.paradas += 1
            return Decision("parar", self.estado, self.modo_velocidad, "SENAL PARE detectada: deteniendo",
                            f"PARE: faltan {self.cfg.tiempo_pare:.1f}s")

        if verde_grande and self._c_verde >= self.cfg.frames_confirmacion:
            if not self._verde_activo:
                self._verde_activo = True
                self.senales_siga += 1
                evento = "SENAL SIGA detectada: continuando"
        elif verde is None:
            self._verde_activo = False

        accion, detalle = self._seguir_linea(linea)
        return Decision(accion, self.estado, self.modo_velocidad, evento, detalle)

    @classmethod
    def _normalizar_senal_cnn(cls, prediccion) -> Optional[str]:
        """Convierte una prediccion CNN numerica o textual a una clase canonica."""
        clase = getattr(prediccion, "clase", None)
        if clase:
            texto = str(clase).strip().upper().replace(" ", "_")
            aliases = {
                "VELOCIDAD_60_KM/H": "VELOCIDAD_60",
                "VELOCIDAD_60_KM_H": "VELOCIDAD_60",
                "60": "VELOCIDAD_60",
            }
            return aliases.get(texto, texto)

        indice = getattr(prediccion, "id_clase", None)
        if indice is not None:
            try:
                return cls.CLASES_CNN.get(int(indice))
            except (TypeError, ValueError):
                return None
        if isinstance(prediccion, str):
            return cls._normalizar_senal_cnn_texto(prediccion)
        return None

    @classmethod
    def _normalizar_senal_cnn_texto(cls, texto: str) -> Optional[str]:
        texto = texto.strip().upper().replace(" ", "_")
        return {
            "PARE": "PARE",
            "SIGA": "SIGA",
            "ZONA_ESCOLAR": "ZONA_ESCOLAR",
            "VELOCIDAD_60": "VELOCIDAD_60",
            "VELOCIDAD_60_KM/H": "VELOCIDAD_60",
            "VELOCIDAD_60_KM_H": "VELOCIDAD_60",
            "60": "VELOCIDAD_60",
        }.get(texto)

    # ------------------------------------------------------------------
    def _seguir_linea(self, linea):
        cfg = self.cfg
        if not linea.visible:
            self._perdida += 1
            if self._perdida <= cfg.frames_busqueda:
                lado = "izquierda" if self._ultimo_error < 0 else "derecha"
                return lado, f"linea perdida: buscando a la {lado}"
            return "parar", "linea perdida: detenido"

        self._perdida = 0
        self._ultimo_error = linea.error
        e = abs(linea.error)
        lado = "izquierda" if linea.error < 0 else "derecha"

        if e <= cfg.zona_muerta:
            self._alternar = False
            return "adelante", f"centrada (e={linea.error:+.2f})"
        if e >= cfg.giro_fuerte:
            self._alternar = False
            return lado, f"giro fuerte (e={linea.error:+.2f})"
        # error moderado: alternar giro / avance
        self._alternar = not self._alternar
        if self._alternar:
            return lado, f"correccion (e={linea.error:+.2f})"
        return "adelante", f"avance corrigiendo (e={linea.error:+.2f})"
