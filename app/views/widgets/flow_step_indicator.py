"""Reusable circle navigation. All request state is supplied by its controller."""
from math import sin, pi
from PyQt6.QtCore import QCoreApplication, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget
from app.ui.theme_manager import ThemeManager


def _theme_tokens():
    try:
        from app.ui.icon_provider import IconProvider
        manager = IconProvider.manager().theme_manager
        mode = manager.effective_theme() if manager else "light"
        accent = manager.accent if manager else "blue"
        return ThemeManager.tokens_for(mode, accent)
    except Exception:
        return ThemeManager.tokens_for("light", "blue")


class FlowStepButton(QPushButton):
    def __init__(self,label,parent=None):
        super().__init__(parent)
        self.label=label;self.count=0;self.badge=0;self.halo=None
        self.setCheckable(True);self.setMinimumSize(110,112)
        self.setAccessibleName(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tokens = _theme_tokens()
        center=QPointF(self.width()/2,32)
        if self.halo:
            for radius,alpha in ((31,25),(28,50),(26,90)):
                color=QColor(self.halo);color.setAlpha(alpha)
                painter.setPen(QPen(color,4));painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(center,radius,radius)
        active=self.isChecked()
        painter.setPen(QPen(QColor(tokens["accent"] if active else tokens["border"]),2))
        painter.setBrush(QColor(tokens["accent"] if active else tokens["surface"]))
        painter.drawEllipse(center,22,22)
        painter.setPen(QColor(tokens["button_text"] if active else tokens["text"]))
        font=painter.font();font.setBold(True);font.setPointSize(12);painter.setFont(font)
        painter.drawText(QRectF(center.x()-22,10,44,44),Qt.AlignmentFlag.AlignCenter,str(self.count))
        font.setPointSize(10);painter.setFont(font)
        painter.setPen(QColor(tokens["accent"] if active else tokens["muted"]))
        painter.drawText(QRectF(0,60,self.width(),24),Qt.AlignmentFlag.AlignCenter,self.label)
        if self.badge:
            font.setPointSize(9);painter.setFont(font);painter.setPen(QColor(tokens["accent"]))
            painter.drawText(QRectF(0,85,self.width(),22),Qt.AlignmentFlag.AlignCenter,f"● {self.badge} {QCoreApplication.translate('UI', 'nova(s)')}")
        if self.hasFocus():
            painter.setPen(QPen(QColor(tokens["muted"]),1,Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawRoundedRect(self.rect().adjusted(2,2,-2,-2),8,8)


class FlowStepIndicator(QWidget):
    step_clicked=pyqtSignal(int)
    LABELS=("Entrada","Atendimento","Preparação","Entrega","Finalizadas")

    def __init__(self,parent=None):
        super().__init__(parent)
        self.labels = tuple(QCoreApplication.translate("UI", label) for label in self.LABELS)
        self.buttons=[];self.counts=[0]*5;self.badge=0;self.selected=0;self.phase=0
        layout=QHBoxLayout(self);layout.setSpacing(12);layout.setContentsMargins(4,4,4,4)
        for i,label in enumerate(self.labels):
            button=FlowStepButton(label,self)
            button.clicked.connect(lambda _checked=False,index=i:self.select(index))
            self.buttons.append(button);layout.addWidget(button,1)
        self.timer=QTimer(self);self.timer.setInterval(100);self.timer.timeout.connect(self._animate)
        self._refresh()

    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(_theme_tokens()["border"]),2))
        for first,second in zip(self.buttons,self.buttons[1:]):
            left=QPointF(first.x()+first.width()/2+25,first.y()+32)
            right=QPointF(second.x()+second.width()/2-25,second.y()+32)
            painter.drawLine(left,right)

    def select(self,index):
        self.selected=index;self._refresh();self.step_clicked.emit(index)

    def set_counts(self,counts,badge=0):
        self.counts=list(counts);self.badge=badge;self._refresh()

    def _refresh(self):
        for i,button in enumerate(self.buttons):
            button.count=self.counts[i];button.badge=self.badge if i==0 else 0
            button.setAccessibleName(f"{self.labels[i]}: {self.counts[i]}" + (f", {self.badge} {QCoreApplication.translate('UI', 'nova(s)')}" if i==0 and self.badge else ""))
            button.setChecked(i==self.selected);button.update()
        self.update()

    def alert(self):
        self.phase=0;self.timer.start()

    def stop_alert(self):
        self.timer.stop();self.buttons[0].halo=None;self.buttons[0].update()

    def _animate(self):
        self.phase+=1
        if self.phase>=30:self.stop_alert();return
        weight=(sin(self.phase*pi/10)+1)/2
        halo = QColor(_theme_tokens()["accent"])
        halo.setAlpha(round(50 + 120 * weight))
        self.buttons[0].halo=halo
        self.buttons[0].update()
