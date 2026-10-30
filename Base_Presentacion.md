# Base para presentación — Robot autónomo seguidor de línea

## 1. Problema y objetivo

### Problema

El robot debe recorrer una pista de forma autónoma, seguir una línea guía y
responder correctamente ante dos señales:

- **Octágono rojo:** PARE durante el tiempo definido por el docente.
- **Octágono verde:** SIGA y continúe el recorrido.

### Objetivo

Implementar un algoritmo de visión artificial en tiempo real que permita:

1. Detectar la línea.
2. Corregir la trayectoria.
3. Reconocer las señales PARE y SIGA.
4. Controlar el movimiento sin aprendizaje profundo ni modelos preentrenados.

## 2. Metodología general

La solución se organiza en cinco bloques:

**Captura → Percepción → Decisión → Actuación → Evaluación**

1. **Captura:** la cámara entrega el último fotograma disponible.
2. **Percepción:** se extraen la línea y las señales mediante procesamiento
   clásico de imágenes.
3. **Decisión:** una máquina de estados interpreta las detecciones.
4. **Actuación:** el robot recibe una orden de avance, giro o parada.
5. **Evaluación:** se registran tiempo, descarrilamientos, señales cumplidas,
   intervenciones y recuperaciones.

El procesamiento trabaja con imágenes de **640 × 480 píxeles** y puede probarse
con webcam, cámara IP, video o robot simulado antes de usar el robot real.

## 3. Etapas del procesamiento

### Etapa 1 — Adquisición de imagen

- Capturar la imagen desde webcam, celular o video.
- Redimensionar el fotograma.
- Conservar el último fotograma para evitar retrasos del búfer de red.
- Detener el robot si la cámara falla durante varios fotogramas.

### Etapa 2 — Región de interés

- Analizar únicamente el **45 % inferior** de la imagen.
- Concentrar el procesamiento en la zona de pista situada frente al robot.
- Reducir ruido, costo computacional y detecciones irrelevantes.

### Etapa 3 — Segmentación de la línea

- Convertir la región de interés a escala de grises.
- Aplicar suavizado gaussiano.
- Verificar que exista contraste suficiente.
- Separar línea y piso mediante umbral fijo u Otsu.
- Eliminar píxeles muy saturados para no confundir señales con línea.

### Etapa 4 — Limpieza y análisis de la línea

- Aplicar apertura morfológica para eliminar puntos aislados.
- Aplicar cierre morfológico para unir discontinuidades.
- Seleccionar el contorno válido de mayor área.
- Calcular su centroide.
- Obtener el error lateral respecto al centro del robot:

  `error = (centro_de_la_línea - centro_de_la_imagen) / centro_de_la_imagen`

Interpretación:

- **Error negativo:** la línea está a la izquierda.
- **Error cercano a cero:** el robot está centrado.
- **Error positivo:** la línea está a la derecha.

### Etapa 5 — Detección de señales

- Convertir la imagen a HSV.
- Crear máscaras para rojo y verde mediante segmentación por color.
- Usar dos rangos HSV para el rojo por su posición en el espacio de color.
- Limpiar las máscaras con operaciones morfológicas.
- Analizar contornos y filtrar por:
  - área;
  - aproximación poligonal de 7 a 10 vértices;
  - convexidad y solidez;
  - relación de aspecto;
  - circularidad;
  - relación con el círculo envolvente.

La señal solo se acepta cuando el color y la geometría son compatibles con un
octágono.

### Etapa 6 — Confirmación temporal

- Confirmar una señal después de **3 fotogramas** válidos.
- Usar un contador con fuga: un fotograma fallido reduce la confianza, pero no
  reinicia todo el conteo.
- Ignorar temporalmente el mismo octágono rojo después de reanudar el recorrido.
- Evitar falsos positivos causados por ruido, desenfoque o vibración.

### Etapa 7 — Decisión de movimiento

La máquina de estados tiene dos estados:

| Estado | Comportamiento |
|---|---|
| **SIGUIENDO** | Corrige la trayectoria y atiende nuevas señales. |
| **PARADO (PARE)** | Mantiene la parada durante el tiempo configurado y luego reanuda. |

Reglas de control de trayectoria:

- `|error| ≤ 0.12`: avanzar recto.
- `|error| ≥ 0.45`: girar hacia la línea.
- Error intermedio: alternar giro y avance para corregir sin perder progreso.
- Línea perdida: buscar hacia el último lado conocido y detenerse si no se
  recupera.

Reglas para señales:

- **PARE rojo confirmado:** cambiar a `PARADO` y enviar orden de parada.
- **SIGA verde confirmado:** registrar el evento y continuar siguiendo la línea.

### Etapa 8 — Actuación y seguridad

Las decisiones se convierten en comandos del robot:

| Acción | Comando |
|---|---|
| Adelante | `w` |
| Izquierda | `a` |
| Derecha | `d` |
| Parar | `x` |

La parada de seguridad se activa cuando:

- se pierde la fuente de video;
- la línea no se recupera;
- se pulsa la pausa manual;
- se cierra el programa;
- ocurre un error fatal.

## 4. Flujo resumido para la diapositiva principal

```text
Imagen de cámara
       ↓
ROI inferior
       ↓
Segmentación de línea ──→ Centroide ──→ Error lateral ──→ Dirección
       │
       └──→ HSV rojo/verde ──→ Contornos y geometría ──→ PARE/SIGA
                                                        ↓
                                             Máquina de estados
                                                        ↓
                                             Comando al robot
```

## 5. Diagrama de flujo de la metodología

```mermaid
flowchart TD
    A([Inicio]) --> B[Capturar fotograma]
    B --> C{¿Fotograma válido?}
    C -- No --> D[Enviar parada de seguridad]
    D --> E{¿Se alcanzó el límite de fallos?}
    E -- No --> B
    E -- Sí --> Z([Finalizar])

    C -- Sí --> F[Redimensionar imagen]
    F --> G[Recortar ROI inferior]
    G --> H[Procesar línea:<br/>gris, suavizado, umbral y morfología]
    H --> I[Contorno y centroide]
    I --> J[Calcular error lateral]

    F --> K[Procesar señales:<br/>HSV, máscaras y morfología]
    K --> L[Contornos y validación geométrica]
    L --> M[Clasificar PARE rojo o SIGA verde]
    M --> N[Confirmar señal en 3 fotogramas]

    J --> O{¿Estado PARADO?}
    N --> O
    O -- Sí --> P{¿Terminó el tiempo de PARE?}
    P -- No --> Q[Enviar parar]
    P -- Sí --> R[Reanudar y bloquear<br/>el mismo PARE temporalmente]

    O -- No --> S{¿PARE confirmado?}
    S -- Sí --> T[Cambiar a PARADO]
    T --> Q
    S -- No --> U{¿SIGA confirmado?}
    U -- Sí --> V[Registrar SIGA y continuar]
    U -- No --> W[Continuar control de trayectoria]
    V --> W
    R --> W

    W --> X{¿Línea visible?}
    X -- No --> Y{¿Dentro de búsqueda?}
    Y -- Sí --> Y1[Buscar hacia el último lado conocido]
    Y -- No --> Q
    X -- Sí --> AA{Magnitud del error}
    AA -- Pequeña --> AB[Avanzar recto]
    AA -- Moderada --> AC[Alternar giro y avance]
    AA -- Grande --> AD[Girar hacia la línea]

    AB --> AE[Enviar comando al robot]
    AC --> AE
    AD --> AE
    Y1 --> AE
    Q --> AE
    AE --> AF{¿Pausa, tecla q o error fatal?}
    AF -- No --> B
    AF -- Sí --> AG[Enviar parada y liberar recursos]
    AG --> Z
```

**Lectura del flujo:** la cámara alimenta dos procesos de percepción en paralelo:
uno estima la posición de la línea y el otro identifica las señales. La máquina
de estados combina ambas salidas para priorizar la parada, mantener el seguimiento
o recuperar la trayectoria. Finalmente, la orden se envía al robot y el ciclo se
repite hasta terminar o activar una parada segura.

## 6. Técnicas utilizadas y cumplimiento

La solución utiliza únicamente técnicas autorizadas en el reto:

- recorte de región de interés;
- redimensionamiento;
- escala de grises y HSV;
- umbralización fija y Otsu;
- segmentación por color;
- suavizado gaussiano;
- apertura y cierre morfológico;
- detección y análisis de contornos;
- centroide, área, perímetro y relación de aspecto;
- aproximación poligonal;
- convexidad, circularidad y solidez.

**No se utilizan:** redes neuronales, deep learning, YOLO, SSD, Faster R-CNN,
cascadas Haar, modelos preentrenados ni servicios externos de inteligencia
artificial.

## 7. Diferenciación de la estrategia

Los elementos propios de la solución son:

- procesamiento del último fotograma para reducir retrasos;
- confirmación temporal de señales en varios fotogramas;
- contador con fuga para tolerar pequeñas pérdidas de detección;
- validación geométrica para rechazar círculos y cuadrados con color similar;
- recuperación de la línea hacia el último lado conocido;
- separación entre percepción, decisión, actuación y visualización;
- robot simulado para probar la lógica sin conexión Bluetooth.

## 8. Resultados que deben mostrarse

Completar esta tabla con datos medidos durante los recorridos reales:

| Métrica | Intento 1 | Intento 2 | Intento 3 | Mejor / promedio |
|---|---:|---:|---:|---:|
| Tiempo total (s) | — | — | — | — |
| Señales PARE cumplidas | — | — | — | — |
| Señales SIGA cumplidas | — | — | — | — |
| Descarrilamientos | — | — | — | — |
| Intervenciones humanas | — | — | — | — |
| Recuperaciones de trayectoria | — | — | — | — |

Evidencias visuales recomendadas:

- video anotado del recorrido;
- captura de la ROI y la máscara de línea;
- detección de un octágono rojo;
- detección de un octágono verde;
- estado y acción mostrados sobre el fotograma;
- tabla final de recorridos.

## 9. Análisis: aciertos, limitaciones y mejoras

### Aciertos

- La trayectoria se corrige usando un error lateral normalizado.
- Las señales se validan por color y forma.
- PARE requiere confirmación antes de detener el robot.
- La pérdida temporal de la línea no provoca una parada inmediata.
- El sistema conserva una parada segura ante fallos.

### Limitaciones

- Los rangos HSV dependen de la iluminación y de la cámara.
- Sombras u objetos oscuros pueden competir con la línea.
- La estrategia de control es discreta y no proporcional.
- Las curvas muy cerradas pueden requerir más fotogramas de búsqueda.
- La cámara IP puede introducir interrupciones o latencia.

### Mejoras propuestas

- Calibrar HSV con las condiciones reales de la pista.
- Ajustar ROI, umbrales y área mínima de señal.
- Medir y comparar los tiempos de recorrido.
- Ajustar la frecuencia de los pulsos de giro según el error.
- Evaluar la estrategia con diferentes niveles de iluminación y velocidad.

## 10. Orden sugerido para la presentación

1. **Reto:** qué debe hacer el robot.
2. **Objetivo:** qué se implementó y qué restricciones se respetaron.
3. **Metodología:** captura, percepción, decisión y actuación.
4. **Procesamiento de línea:** ROI, segmentación, centroide y error.
5. **Procesamiento de señales:** HSV, contornos y geometría.
6. **Control:** máquina de estados y reglas de movimiento.
7. **Resultados:** tabla, video y evidencias visuales.
8. **Diferenciación:** decisiones propias de la estrategia.
9. **Limitaciones y mejoras:** qué funcionó y qué se debe ajustar.
10. **Conclusión:** cumplimiento del reto y desempeño observado.

## 11. Conclusión para la diapositiva final

Se desarrolló un sistema de visión artificial clásico que permite al robot seguir
una línea, corregir su trayectoria y responder ante señales PARE y SIGA en tiempo
real. La solución cumple las restricciones del reto porque implementa
explícitamente la segmentación, el análisis geométrico y la lógica de control sin
utilizar aprendizaje profundo ni detectores preentrenados. El desempeño final se
debe sustentar con las métricas obtenidas en la pista y con evidencia visual del
recorrido.
