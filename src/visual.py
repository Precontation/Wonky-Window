from dataclasses import dataclass
from qframelesswindow import AcrylicWindow


@dataclass
class VisualConfig:
    blurred: bool = False
    window_shadow: bool = True


class WindowEffects:
    def __init__(self, window: AcrylicWindow) -> None:
        self.window = window

    def set_acrylic_enabled(self, enable: bool, opacity: float) -> None:
        self.window.setWindowOpacity(opacity)

        if enable:
            self.window.windowEffect.setAcrylicEffect(self.window.winId(), "7D7D7D")
        else:
            self.window.windowEffect.setAcrylicEffect(self.window.winId(), "7D7D7D")
            self.window.windowEffect.removeBackgroundEffect(self.window.winId())

    def set_shadow_enabled(self, enable: bool) -> None:
        if enable:
            self.window.windowEffect.addShadowEffect(self.window.winId())
        else:
            self.window.windowEffect.removeShadowEffect(self.window.winId())
