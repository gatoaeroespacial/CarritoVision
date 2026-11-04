"""
visualizacion.py - Clase Visualizador: dibuja lo que el algoritmo esta "viendo".
(Los textos usan solo ASCII porque las fuentes de OpenCV no dibujan tildes.)
"""
import cv2
import numpy as np

COLORES = {
    "rojo": (0, 0, 255),
    "verde": (0, 200, 0),
    "PARE": (0, 0, 255),
    "SIGA": (0, 220, 0),
    "ZONA_ESCOLAR": (0, 215, 255),    # Amarillo / Naranja en BGR
    "VELOCIDAD_60": (255, 140, 0),    # Azul claro en BGR
}


class Visualizador:
    def __init__(self, cfg):
        self.cfg = cfg

    def dibujar(
        self,
        frame,
        linea,
        senales=None,
        decision=None,
        fps=0.0,
        pausado=False,
        pred_cnn=None,
    ):
        img = frame.copy()
        alto, ancho = img.shape[:2]
        centro = ancho // 2
        y0 = linea.y0
        y1 = int(alto * getattr(self.cfg, "roi_fin", 1.0))

        # ROI y zona muerta
        cv2.rectangle(img, (0, y0), (ancho - 1, y1 - 1), (255, 255, 0), 1)
        zm = int(self.cfg.zona_muerta * ancho / 2)
        cv2.line(img, (centro - zm, y0), (centro - zm, y1), (200, 200, 0), 1)
        cv2.line(img, (centro + zm, y0), (centro + zm, y1), (200, 200, 0), 1)
        cv2.line(img, (centro, y0), (centro, y1), (255, 255, 255), 1)

        # Línea de trayectoria
        if linea.visible:
            cv2.drawContours(img, [linea.contorno], -1, (0, 255, 255), 2)
            cv2.circle(img, (linea.cx, linea.cy), 7, (255, 0, 255), -1)
            cv2.line(img, (centro, linea.cy), (linea.cx, linea.cy), (255, 0, 255), 2)

        # Señales clásicas Reto 1 (si existen)
        if senales and isinstance(senales, dict):
            for nombre, s in senales.items():
                if s is None:
                    continue
                x, y, w, h = s.bbox
                col = COLORES.get(nombre, (0, 255, 255))
                cv2.rectangle(img, (x, y), (x + w, y + h), col, 2)
                etiqueta = "PARE" if nombre == "rojo" else "SIGA"
                cv2.putText(img, f"{etiqueta} {s.area_rel * 100:.1f}%", (x, max(15, y - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)

        # Señal predicha por CNN (Reto 2)
        cnn_txt = "CNN: sin candidato"
        if pred_cnn is not None:
            clase_cnn = getattr(pred_cnn, "clase", None)
            conf_cnn = getattr(pred_cnn, "confianza", 0.0)
            es_val = getattr(pred_cnn, "es_valida", False)
            bbox_cnn = getattr(pred_cnn, "bbox", None)

            if bbox_cnn is not None:
                x, y, w, h = bbox_cnn
                cv2.rectangle(img, (x, y), (x + w, y + h), (255, 255, 0), 2)

            if es_val and clase_cnn:
                col_senal = COLORES.get(clase_cnn, (0, 255, 255))
                cnn_txt = f"CNN: {clase_cnn} ({conf_cnn * 100:.1f}%)"
            elif pred_cnn is not None:
                cnn_txt = f"CNN: baja confianza ({conf_cnn * 100:.1f}%)"

        cv2.rectangle(img, (ancho - 300, 70), (ancho - 10, 105), (30, 30, 30), -1)
        cv2.putText(img, cnn_txt, (ancho - 292, 94),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)

        # Panel superior de información (HUD)
        cv2.rectangle(img, (0, 0), (ancho, 65), (0, 0, 0), -1)
        estado_txt = "PAUSA MANUAL" if pausado else (decision.estado.value if decision else "N/A")
        accion_txt = decision.accion.upper() if decision else "N/A"
        cv2.putText(img, f"Estado: {estado_txt}   Accion: {accion_txt}", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

        # Modo de velocidad y señal que lo estableció
        modo_vel = getattr(decision, "velocidad", None)
        if modo_vel:
            vel_txt = "VELOCIDAD: ZONA ESCOLAR / LENTA" if modo_vel.name == "LENTA" \
                else "VELOCIDAD: NORMAL / 60 km/h"
        else:
            vel_txt = "VELOCIDAD: N/A"
        cv2.putText(img, f"{vel_txt}  FPS:{fps:4.1f}", (8, 48),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1)

        detalle = decision.detalle if decision else ""
        if detalle:
            cv2.putText(img, detalle[:62], (8, 125),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
        ultima_senal = getattr(decision, "senal_detectada", None) if decision else None
        if ultima_senal:
            cv2.putText(img, f"Ultima senal confirmada: {ultima_senal}", (8, 145),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                        COLORES.get(ultima_senal, (255, 255, 255)), 1)

        return img

    @staticmethod
    def mascara_a_bgr(linea, ancho, alto):
        """Mascara del ROI colocada en un lienzo del tamano del fotograma."""
        lienzo = np.zeros((alto, ancho), np.uint8)
        if linea.mascara is not None:
            y1 = linea.y0 + linea.mascara.shape[0]
            lienzo[linea.y0:y1, :] = linea.mascara
        return cv2.cvtColor(lienzo, cv2.COLOR_GRAY2BGR)
