# Reto 2 - Robot Seguidor de Línea con Redes Neuronales Convolucionales (CNN)

Sistema de visión artificial para robot seguidor de línea capaz de reconocer cuatro señales de tránsito mediante **Deep Learning (CNN)** y modular su velocidad o detenerse en tiempo real:
- **PARE**: Detención completa y obligatoria hasta identificar la señal de SIGA (máxima prioridad).
- **SIGA**: Inicia o continúa la marcha tras una parada.
- **ZONA ESCOLAR**: Reduce considerablemente la velocidad (envío de comando adelante 'w' cada 2.0s).
- **VELOCIDAD DE 60 km/h**: Aumenta o conserva la velocidad normal (envío de comando adelante 'w' cada 0.5s).

---

## 1. Estructura de archivos (`master_pc/`)

```text
master_pc/
├── modelos/
│   └── MobileNet.keras         # Pesos calculados de la red convolucional (4 clases)
├── clasificador_senales.py     # Clase ClasificadorSenales (carga .keras y predice fotos)
├── cerebro.py                  # Máquina de estados (SIGUIENDO / PARADO) y modulación de velocidad
├── control_robot.py            # ControladorRobot (regulación de frecuencia de pulsos 'w')
├── detector_linea.py           # Detección de trayectoria y cálculo de error sobre la línea
├── procesamiento_paralelo.py   # Workers independientes para Reto 1 y la CNN
├── camara.py                   # Manejo de cámara IP celular / webcam / video
├── visualizacion.py            # HUD con estado, velocidad, señal detectada y confianza
├── config.py                   # Parámetros y calibración centralizada
├── main.py                     # Punto de entrada de la aplicación
├── media/                      # Videos de prueba (.mp4)
├── herramientas/               # Scripts auxiliares
└── tests/
    ├── test_reto1.py           # Pruebas unitarias Reto 1 (método tradicional)
    ├── test_reto2.py           # Pruebas unitarias Reto 2 (CNN, velocidad y prioridad de PARE)
    └── test_procesamiento_paralelo.py # Pruebas de coordinación entre los workers
```

---

## 2. Uso de la clase `ClasificadorSenales`

La clase [`ClasificadorSenales`](clasificador_senales.py) carga el modelo de forma optimizada y permite clasificar tanto rutas de fotos en disco como matrices en memoria (`np.ndarray` BGR de OpenCV):

### A. Desde Python:
```python
from clasificador_senales import ClasificadorSenales

clasificador = ClasificadorSenales() # Carga automáticamente modelos/MobileNet.keras
resultado = clasificador.predecir("ruta/a/foto.jpg")

print("Señal detectada:", resultado.clase)         # ej. "ZONA_ESCOLAR"
print("Confianza:", resultado.confianza)           # ej. 0.942
print("Probabilidades:", resultado.probabilidades) # dict con las 4 clases
```

### B. Desde la línea de comandos:
```powershell
uv run python master_pc/clasificador_senales.py ruta/a/foto.jpg --umbral 0.60
```

---

## 3. Control de Velocidad del Robot

El robot mBot recibe comandos por Bluetooth (`w` adelante, `a` izquierda, `d` derecha, `x` parar). La velocidad se modula según el requerimiento mediante la **frecuencia de envío**:

- **Velocidad Normal (60 km/h)**:
  Se envía el comando de avance `'w'` cada **0.5 segundos** (frecuencia alta $\rightarrow$ mayor velocidad promedio).
- **Velocidad Reducida (Zona Escolar)**:
  Se envía el comando de avance `'w'` cada **2.0 segundos** (frecuencia baja $\rightarrow$ avance pausado y claramente diferenciable).
- **PARE**:
  Se envía `'x'` y el robot permanece detenido. Las señales de Zona Escolar o 60 km/h son ignoradas mientras está en PARE.

---

## 4. Comandos de Ejecución y Pruebas

## 5. Procesamiento concurrente

Cada fotograma se publica una sola vez y se procesa en dos hilos independientes:

- `reto1`: detecta la línea y las señales clásicas PARE/SIGA mediante HSV y contornos.
- `modelo-cnn`: ejecuta la inferencia de la CNN cuando está habilitada.

El bucle principal espera ambos resultados del mismo número de fotograma antes de
tomar la decisión y enviar el comando al robot. Si el modo CNN se desactiva, solo
se inicia el hilo de Reto 1.

Antes de invocar la CNN, `detector_candidato.py` busca una región coloreada de
señal en la zona superior del fotograma y entrega únicamente ese recorte al
clasificador. Esto evita que la línea negra, el piso y el chasis se conviertan
en parte de la entrada de la red. Si no se encuentra una región candidata, la
predicción queda inválida y no cambia el estado del robot. Los recortes usados
durante el entrenamiento deben conservar una composición equivalente (señal
con un margen pequeño de fondo), y el preprocesamiento debe coincidir con la
arquitectura del modelo exportado.

### Pruebas automáticas (unit tests):
```powershell
uv run python -m unittest discover -s master_pc/tests -v
```

### Ejecutar simulación con video (sin robot):
```powershell
uv run python master_pc/main.py --fuente media/prueba.mp4 --simulado
```

### Conectar al robot real con cámara IP del celular:
```powershell
uv run python master_pc/main.py --fuente http://IP_CELULAR:8080/video --mac AA:BB:CC:DD:EE:FF
```
