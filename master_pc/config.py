"""
config.py - Parametros ajustables del Reto 1 y Reto 2 en un solo lugar.

Si algo no funciona con la luz real de la pista, casi siempre se
arregla cambiando un valor de este archivo (o con los argumentos de main.py),
NUNCA tocando el Arduino.
"""
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class Configuracion:
    # ---------------- Fuente de video ----------------
    fuente: str = "http://192.168.137.240:4747/video"  # URL del celular, webcam o archivo
    rotacion: int = 90           # 90 = rotar 90 grados a la derecha para enderezar el video
    ancho: int = 480             # todos los fotogramas se redimensionan a formato vertical
    alto: int = 640
    max_fallos_camara: int = 5   # fotogramas fallidos seguidos antes de abortar

    # ---------------- Robot (Bluetooth) ----------------
    #mac: str = "00:1B:10:31:0A:AB"   # 
    mac: str = "00:1B:10:21:2C:1B"
    puerto_bt: int = 1
    simulado: bool = False       # True = no envia nada al robot, solo imprime comandos
    invertir_giro: bool = False  # True si el robot gira al reves de lo esperado
    intervalo_envio: int = 15    # enviar comando repetido cada N fotogramas

    # ---------------- Reto 2: CNN y Control de Velocidad ----------------
    usar_cnn: bool = True                               # True = reconocimiento por CNN (Reto 2)
    ruta_modelo: str = "modelos/MobileNet.keras"        # Modelo entrenado
    umbral_confianza_cnn: float = 0.60                  # Probabilidad minima requerida
    frames_confirmacion_cnn: int = 2                    # Fotogramas consecutivos para confirmar señal
    cadencia_cnn: int = 5                               # Evaluar CNN cada N fotogramas
    cnn_saturacion_minima: int = 55                     # Colores de las señales frente al piso
    cnn_valor_minimo: int = 45
    cnn_area_minima: float = 0.002                      # Area minima del candidato dentro del ROI
    cnn_lado_minimo: int = 12
    cnn_margen: int = 12

    # Modulacion de velocidad (frecuencia de envio de comandos de avance 'w'):
    # Mayor velocidad: pulso cada 0.5s; Menor velocidad (Zona Escolar): pulso cada 2.0s
    intervalo_adelante_normal: float = 0.5              # s entre pulsos adelante a velocidad normal (60 km/h)
    intervalo_adelante_lento: float = 2.0               # s entre pulsos adelante a velocidad reducida (Zona Escolar)
    intervalo_giro: float = 0.10                        # s entre pulsos de correccion de direccion (giro)

    # Mapeo de indices de clase de la CNN a nombres de señal
    clases_cnn: Dict[int, str] = field(default_factory=lambda: {
        0: "PARE",
        1: "SIGA",
        2: "ZONA_ESCOLAR",
        3: "VELOCIDAD_60",
    })

    # ---------------- Deteccion de la linea ----------------
    linea_oscura: bool = True    # True = linea negra sobre piso claro
    roi_inicio: float = 0.10     # 2do cuarto contando desde abajo (50 % al 75 % de la altura)
    roi_fin: float = 0.40        # excluye la parte inferior extrema donde estorba el robot
    umbral_linea: int = 0        # 0 = umbral automatico (Otsu); 1-254 = umbral fijo
    contraste_minimo: int = 40   # si la zona es casi uniforme se asume "sin linea"
    area_minima_linea: float = 0.004   # fraccion minima del ROI para aceptar la linea
    saturacion_vivida: int = 110       # pixeles muy coloridos (senales) NO son linea
    valor_vivido: int = 90

    # ---------------- Control de direccion ----------------
    zona_muerta: float = 0.12    # |error| menor a esto => avanzar recto
    giro_fuerte: float = 0.45    # |error| mayor a esto => solo girar (sin avanzar)
    frames_busqueda: int = 12    # fotogramas girando hacia el ultimo lado si se pierde la linea

    # ---------------- Reto 1: Señales clasicas por HSV (octágonos) ----------------
    tiempo_pare: float = 5.0     # segundos detenido en PARE en modo clasico
    area_min_senal: float = 0.012      # fraccion del fotograma para "actuar" ante la senal
    area_min_deteccion: float = 0.002  # fraccion minima para dibujarla/mostrarla
    frames_confirmacion: int = 3       # fotogramas seguidos para confirmar una senal clasica
    frames_rearme: int = 5             # fotogramas sin ver rojo para volver a armar el PARE clasico
    max_ignorar_rojo: float = 8.0      # s maximos ignorando el rojo tras reanudar

    # Rangos HSV (OpenCV: H 0-179, S 0-255, V 0-255)
    rojo_a: tuple = ((0, 70, 50), (12, 255, 255))
    rojo_b: tuple = ((168, 70, 50), (179, 255, 255))
    verde: tuple = ((35, 60, 40), (90, 255, 255))

    # ---------------- Salida ----------------
    ventana: bool = True
    guardar_video: str = ""
