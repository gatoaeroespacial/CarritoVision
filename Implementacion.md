# Reto 1: robot autónomo seguidor de línea

## Identificación

| Campo | Información |
|---|---|
| Proyecto | Cerebro de un robot autónomo seguidor de línea |
| Equipo | **Completar** |
| Integrantes | **Completar** |
| Curso / docente | **Completar** |
| Fecha | **Completar** |
| Hardware | mBot/robot móvil, cámara y comunicación Bluetooth |
| Software | Python, OpenCV y NumPy |

## Resumen

La implementación procesa en tiempo real el último fotograma disponible de una cámara.
A partir de ese fotograma identifica la línea guía, calcula su desviación con respecto
al centro del vehículo, reconoce octágonos rojos y verdes y decide una acción de
movimiento. La solución no utiliza aprendizaje profundo, modelos preentrenados,
YOLO, cascadas Haar ni servicios externos de inteligencia artificial.

El sistema conserva separadas las etapas de adquisición, percepción, decisión,
actuación y visualización. Esto permite probar el algoritmo con una cámara, un video
o un robot simulado antes de conectarlo al robot real.

## Objetivos

### Objetivo general

Diseñar e implementar un algoritmo de visión artificial que permita al robot seguir
una línea, corregir su trayectoria y responder ante las señales octagonales PARE y
SIGA sin utilizar técnicas de aprendizaje profundo.

### Objetivos específicos

- Capturar y redimensionar imágenes de una webcam, cámara IP o video.
- Restringir el análisis a la región de interés situada delante del robot.
- Segmentar la línea y calcular su centroide y error lateral.
- Convertir el error visual en acciones `adelante`, `izquierda`, `derecha` o `parar`.
- Detectar por color y geometría las señales rojas y verdes.
- Confirmar señales en varios fotogramas para reducir falsos positivos.
- Detener el robot durante el tiempo configurado ante PARE y reanudarlo después.
- Mantener una parada segura cuando se pierde la cámara, la línea durante demasiado
  tiempo, se pulsa la pausa manual o se cierra el programa.

## Metodología implementada

### 1. Adquisición de imágenes

[`camara.py`](master_pc/camara.py) acepta webcam, URL de celular o archivo de video.
Los fotogramas se redimensionan a 640 x 480 por defecto. Para fuentes en vivo se
utiliza un hilo que conserva únicamente el último fotograma; así se evita procesar
imágenes atrasadas por el búfer de red. Si la cámara falla, el robot recibe una
orden de parada y el programa aborta después de cinco fallos consecutivos.

### 2. Detección de la línea

[`detector_linea.py`](master_pc/detector_linea.py) aplica la siguiente secuencia:

1. Recorta el 45 % inferior de la imagen como región de interés (ROI).
2. Convierte el ROI a escala de grises y aplica suavizado gaussiano.
3. Comprueba el contraste; si la zona es casi uniforme, declara la línea invisible.
4. Separa línea y piso mediante umbral fijo u Otsu automático.
5. Descarta píxeles muy saturados y brillantes para evitar confundir las señales
   de color con la línea.
6. Usa apertura morfológica para quitar puntos aislados y cierre para cerrar huecos.
7. Obtiene contornos externos y selecciona el de mayor área válida.
8. Calcula el centroide mediante momentos.
9. Normaliza el error lateral:

   `error = (cx - ancho/2) / (ancho/2)`

Un error negativo significa que la línea está a la izquierda; uno positivo, que está
a la derecha. El error queda aproximadamente en `[-1, 1]`.

### 3. Detección de PARE y SIGA

[`detector_senales.py`](master_pc/detector_senales.py) trabaja en HSV, un espacio
conveniente para separar el tono del color de su saturación y brillo. Se generan
máscaras con `inRange`; el rojo usa dos intervalos porque su tono se encuentra en
los extremos del eje HSV. Luego se aplican apertura y cierre morfológicos.

Cada contorno se filtra por área relativa y se valida geométricamente con:

- aproximación poligonal (`approxPolyDP`) de 7 a 10 vértices;
- convexidad y solidez mínima;
- relación de aspecto de la caja delimitadora;
- circularidad;
- relación entre el área del contorno y el círculo envolvente.

La combinación evita aceptar como octágono un círculo o un cuadrado. El contorno de
mayor área que supera los filtros se clasifica como `rojo` o `verde`.

### 4. Máquina de estados y decisión

[`cerebro.py`](master_pc/cerebro.py) implementa dos estados:

- `SIGUIENDO`: sigue la línea y atiende señales.
- `PARADO (PARE)`: mantiene la acción `parar` durante `tiempo_pare` segundos
  (5 s por defecto).

Una señal grande debe confirmarse durante tres fotogramas. El contador tiene fuga:
un fotograma fallido resta una confirmación en lugar de reiniciar todo el conteo.
Después de reanudar, el rojo se ignora hasta que desaparece durante cinco fotogramas
o hasta que transcurren ocho segundos; esto evita detenerse repetidamente ante el
mismo octágono. SIGA se reporta como evento y no necesita una maniobra adicional:
el robot continúa siguiendo la línea.

La dirección se decide por magnitud del error:

- `|error| <= 0.12`: avanzar recto.
- `|error| >= 0.45`: girar hacia el lado de la línea.
- Error intermedio: alternar giro y avance para corregir sin perder demasiado
  progreso.
- Línea no visible: buscar hacia el último lado conocido durante 12 fotogramas;
  después detenerse.

### 5. Actuación y seguridad

[`control_robot.py`](master_pc/control_robot.py) traduce las acciones a los comandos
del firmware original: `w` (adelante), `a` (izquierda), `d` (derecha) y `x`
(parar). [`Robot.py`](master_pc/Robot.py) no fue modificado. Existe un robot
simulado con la misma interfaz para validar la lógica sin Bluetooth. Al salir,
perder la fuente de video o cerrar la aplicación se envía una parada de seguridad.
La tecla Espacio activa una pausa manual y `q` termina la ejecución.

### 6. Visualización y trazabilidad

[`visualizacion.py`](master_pc/visualizacion.py) muestra ROI, centro de la imagen,
centroide, contorno, error visual, señales, estado, acción y FPS. También puede
guardar un video anotado para documentar el resultado en el póster.

## Diagrama de flujo

```mermaid
flowchart TD
    A([Inicio]) --> B[Leer configuración y fuente]
    B --> C[Abrir cámara y conectar robot]
    C --> D{¿Se obtuvo fotograma?}
    D -- No, video terminado --> Z[Parar, liberar recursos y finalizar]
    D -- No, fuente en vivo --> D1[Enviar parar y contar fallo]
    D1 --> D2{¿Fallas consecutivas >= límite?}
    D2 -- Sí --> Z
    D2 -- No --> D
    D -- Sí --> E[Redimensionar último fotograma]
    E --> F[Recortar ROI inferior]
    F --> G[Gris, Gauss, contraste y umbralización]
    G --> H[Eliminar colores vivos y aplicar apertura/cierre]
    H --> I[Contorno mayor, área, momentos y error]
    E --> J[Suavizado y conversión BGR a HSV]
    J --> K[Máscaras HSV rojo y verde]
    K --> L[Apertura/cierre morfológico]
    L --> M[Contornos y approxPolyDP]
    M --> N{¿Contorno cumple geometría de octágono?}
    N -- No --> O[Señal ausente]
    N -- Sí --> P[Señal rojo o verde confirmable]
    I --> Q{Estado actual}
    O --> Q
    P --> Q
    Q -- PARADO --> R{¿Terminó tiempo de PARE?}
    R -- No --> S[Enviar parar]
    R -- Sí --> T[Pasar a SIGUIENDO e ignorar rojo temporalmente]
    T --> U
    Q -- SIGUIENDO --> V{¿PARE rojo confirmado y grande?}
    V -- Sí --> W[Cambiar a PARADO, iniciar temporizador, enviar parar]
    V -- No --> X{¿SIGA verde confirmado?}
    X -- Sí --> X1[Registrar SIGA y continuar]
    X -- No --> X1
    X1 --> U{¿Línea visible?}
    U -- No --> Y{¿Aún quedan fotogramas de búsqueda?}
    Y -- Sí --> Y1[Girar hacia último lado]
    Y -- No --> S
    U -- Sí --> AA{Magnitud del error}
    AA -- Zona muerta --> AB[Adelante]
    AA -- Giro fuerte --> AC[Girar al lado del error]
    AA -- Moderado --> AD[Alternar giro y avance]
    S --> AE
    W --> AE
    Y1 --> AE
    AB --> AE
    AC --> AE
    AD --> AE
    AE{¿Pausa manual activa?} -- Sí --> AF[Enviar parar]
    AE -- No --> AG[Enviar acción calculada]
    AF --> AH[Visualizar y/o guardar]
    AG --> AH
    AH --> AI{¿q, error fatal o Ctrl+C?}
    AI -- No --> D
    AI -- Sí --> Z
```

## Relación con los conocimientos de `Documentacion`

| Conocimiento de apoyo | Uso en la implementación | Evidencia |
|---|---|---|
| Composición de imagen y matriz de píxeles | Recortes ROI, redimensionamiento, máscaras y dibujo sobre fotogramas | `camara.py`, `detector_linea.py`, `visualizacion.py` |
| BGR/RGB y espacios de color | OpenCV recibe BGR; la detección de señales convierte explícitamente a HSV | `detector_senales.py` |
| Umbralización | Otsu o umbral fijo para separar la línea; Otsu en el detector geométrico auxiliar | `detector_linea.py`, `detector_formas.py` |
| Operaciones morfológicas | Apertura y cierre para limpiar máscaras y cerrar discontinuidades | `detector_linea.py`, `detector_senales.py` |
| Contornos y propiedades geométricas | Área, perímetro, centroide, convexidad, relación de aspecto y aproximación poligonal | `detector_linea.py`, `detector_senales.py` |
| Operaciones aritméticas | Error normalizado, áreas relativas, circularidad y relleno del círculo envolvente | `detector_linea.py`, `detector_senales.py` |
| K-Means | No se utiliza en la solución final | `4_kmeans_imagenes.py` es material de apoyo, no una dependencia |
| Resta de imágenes | No se utiliza porque la línea y las señales se detectan por apariencia absoluta | `3_operacionesmatemáticas.py` es material de apoyo |

### Técnicas adicionales permitidas y por qué son convenientes

Se utilizan suavizado gaussiano, percentiles de contraste, momentos, convexidad,
circularidad y círculo envolvente. Son operaciones clásicas de procesamiento y
análisis de contornos contempladas por el reto o directamente relacionadas con sus
propiedades básicas. Son convenientes porque:

- el suavizado reduce ruido antes de segmentar;
- el contraste evita que Otsu invente una línea en una imagen uniforme;
- los momentos entregan una posición compacta para calcular la dirección;
- la geometría separa un octágono de objetos con color parecido pero forma distinta;
- el área relativa hace que los umbrales sean menos dependientes de la resolución.

No se consideró necesario K-Means: los colores de las señales tienen rangos HSV
conocidos y la segmentación directa es más interpretable y rápida para control en
tiempo real. Tampoco se usó Canny porque los contornos de las máscaras binarias
resultan suficientes.

## Verificación frente al reto y la rúbrica

| Criterio de la rúbrica | Evidencia lógica | Estado |
|---|---|---|
| Corrección de trayectoria | Error lateral, zona muerta, giro fuerte, alternancia y recuperación por último lado | Implementado; medir correcciones tardías en pista |
| Intervenciones humanas | Operación autónoma; pausa manual solo como seguridad | Implementado; registrar intervenciones reales |
| PARE | Confirmación de 3 fotogramas, detención temporizada y bloqueo de repetición | Implementado y probado |
| SIGA | Clasificación verde, confirmación y continuidad del seguimiento | Implementado y probado |
| Técnicas autorizadas | ROI, HSV, umbralización, segmentación, morfología, suavizado y contornos | Cumple |
| Restricciones | No se encontraron redes, deep learning, modelos preentrenados, Haar o YOLO | Cumple |
| Tiempo de recorrido | El programa puede medir la ejecución, pero no fija un tiempo competitivo | Medir en competencia |
| Diferenciación | Último fotograma, contador con fuga, rechazo geométrico y búsqueda direccional | Justificar oralmente y comparar |
| Comunicación | Este documento describe etapas, decisiones y límites | Preparado para exposición |
| Póster | Incluye metodología, flujo, resultados y campos académicos | Completar evidencias visuales |
| Análisis de resultados | Sección de resultados, limitaciones y mejoras pendiente de datos de pista | Completar tras la competencia |
| Participación | Requiere que cada integrante estudie y explique el flujo | Validar con el equipo |

Las pruebas automatizadas existentes en
[`test_reto1.py`](master_pc/tests/test_reto1.py) ejecutan **15 casos y finalizan
correctamente**. Cubren direcciones izquierda/centro/derecha, ausencia de línea,
rechazo de señales como línea, detección de rojo y verde, rechazo de cuadrados y
círculos, duración y rearme de PARE, búsqueda tras pérdida de línea y comandos
Bluetooth.

La aprobación completa de los criterios competitivos no puede inferirse solo de
las pruebas unitarias. Debe registrarse durante un recorrido real: tiempo total,
descarrilamientos, intervenciones, errores o retrasos ante PARE/SIGA y número de
recuperaciones.

## Resultados

> Completar con datos medidos; no sustituirlos por resultados de pruebas unitarias.

| Métrica | Intento 1 | Intento 2 | Intento 3 | Mejor / promedio |
|---|---:|---:|---:|---:|
| Tiempo total (s) | **—** | **—** | **—** | **—** |
| PARE cumplidos | **—** | **—** | **—** | **—** |
| SIGA cumplidos | **—** | **—** | **—** | **—** |
| Descarrilamientos | **—** | **—** | **—** | **—** |
| Intervenciones humanas | **—** | **—** | **—** | **—** |
| Recuperaciones de trayectoria | **—** | **—** | **—** | **—** |

### Evidencia recomendada

- Video anotado generado con `--guardar-video`.
- Capturas del ROI, máscara de línea y detecciones PARE/SIGA.
- Registro de configuración usada, especialmente `tiempo_pare`, `roi` y
  `area_senal`.
- Tabla de recorridos y una breve explicación de cada error observado.

## Limitaciones y mejoras

- Los rangos HSV dependen de iluminación, cámara y material de las señales; deben
  calibrarse con `herramientas/calibrar_hsv.py` si cambia el entorno.
- El detector de línea supone una línea dominante en el ROI; sombras u objetos
  oscuros pueden competir por el contorno mayor.
- La estrategia de control es discreta y no usa un controlador proporcional; una
  mejora posible es ajustar la frecuencia de pulsos según el error, manteniendo los
  comandos admitidos por el firmware.
- La búsqueda tras pérdida de línea usa el último lado conocido; una pista con
  curvas muy cerradas puede requerir calibrar `frames_busqueda`.
- La cámara IP puede reconectarse, pero la interrupción de video provoca una parada
  deliberada por seguridad.
- `detector_formas.py` es un módulo auxiliar independiente y no participa en el
  flujo principal; la detección de señales usada por la aplicación está en
  `detector_senales.py`.

## Advertencias de cumplimiento

No se identificó en `master_pc` ninguna técnica prohibida por el reto. En particular,
no hay redes neuronales, deep learning, modelos preentrenados, YOLO/SSD/Faster
R-CNN, cascadas Haar ni servicios externos de IA. Las dependencias declaradas son
`opencv-python` y `numpy`.

La comunicación Bluetooth, los hilos de captura, la interfaz de teclado y la
simulación no son métodos de detección automática: son infraestructura de entrada,
actuación, seguridad y prueba. La lógica de percepción sí está implementada
explícitamente en los módulos descritos.

## Guion breve para el póster y la exposición

1. **Problema:** robot móvil que debe seguir una línea y obedecer PARE/SIGA.
2. **Metodología:** captura → ROI → segmentación → contornos → error/señal →
   máquina de estados → comando.
3. **Conceptos:** HSV, Otsu, morfología, centroide, aproximación poligonal y
   estados.
4. **Resultado:** tabla de recorridos, video/capturas y comparación de métricas.
5. **Aporte propio:** confirmación temporal, rechazo geométrico de falsos positivos,
   procesamiento del último fotograma y recuperación direccional.
6. **Conclusiones:** qué funcionó, qué falló, limitaciones y siguiente mejora.
7. **Datos del equipo:** integrantes, curso, docente, repositorio y fecha.

