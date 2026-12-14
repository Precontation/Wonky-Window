import sys
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QSlider,
    QVBoxLayout,
    QComboBox,
    QLabel,
)
from PySide6.QtGui import QCursor, QEnterEvent, QScreen, QWheelEvent
from PySide6.QtCore import QTimer, QEvent, Qt
from qframelesswindow import AcrylicWindow
import time
import os
from collections import deque

if sys.platform == "linux":
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

BOUNCE_FACTOR: float = 0.8
GRAVITY: float = 10
FRICTION: float = 0.5
THROW_POWER: float = 0.5
POP_FACTOR: float = 2

refresh_rate = 60
isBlurred = True


# Class to handle the window stuff, such as the event handling and the settings stuff
class Window(AcrylicWindow):
    def __init__(self):
        # basic setup stuff
        super().__init__()

        self.setWindowTitle("Wonky Window")

        self.setFixedSize(1, 1)
        self.setResizeEnabled(False)

        self.window_widget = QWidget()
        self.setTitleBar(
            self.window_widget
        )  # don't use self.titleBar.hide() here because this takes full screen and lets focus be IMMEDIATELY grabbed

        self.toggleStayOnTop()

        self.hide_from_alt_tab()

        # updating vars setup
        self.last_physics_time: float = time.perf_counter()  # for physics deltas
        self.last_animation_time: float = time.perf_counter()  # for animation deltas
        self.velX: float = 0
        self.velY: float = 0
        self.posX: float = 0
        self.posY: float = 0

        self.screen_offsetX = 0
        self.screen_offsetY = 0
        self.mouseSamples: deque[tuple[int, int, float]] = (
            deque()
        )  # time-limited deque of pos x, pos y, and timestamp
        self.mouseDown: bool = False

        self.screen_width: int = self.screen().availableSize().width()
        self.screen_height: int = self.screen().availableSize().height()

        self.mouseOverSlider = False

        self.physics_timer = QTimer()
        self.physics_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.physics_timer.timeout.connect(self.update_physics)

        # spawning position
        cursorPos = QCursor.pos()
        center_x: int = (
            cursorPos.x() - 50
        )  # subtracting 50, as this is half of the width of the window (center it instead of top left)
        center_y: int = cursorPos.y() - 50

        self.move(center_x, center_y)
        self.posX = center_x
        self.posY = center_y

        self.wasMouseDown = False

        window = self.windowHandle()
        if window is not None:
            window.screenChanged.connect(self.screen_changed)

        self.screen_changed(self.screen())

        self.state = "spawn_animation"

        self.create_layout()

        self.setAcrylicEffectEnabled(False, 0.8)

        self.last_animation_time = time.perf_counter()

        # start the spawning anim!
        self.spawn_animation()

    def setAcrylicEffectEnabled(self, enable: bool, opacity=1.0):
        """set acrylic effect enabled"""
        self.setStyleSheet(f"background:{'transparent' if enable else "#1e1f1f"}")
        self.setWindowOpacity(opacity)

        if enable:
            self.windowEffect.setAcrylicEffect(self.winId(), "7D7D7D")
            # self.windowEffect.removeShadowEffect(self.winId())
        else:
            self.windowEffect.setAcrylicEffect(self.winId(), "7D7D7D")
            # self.windowEffect.removeShadowEffect(self.winId())
            self.windowEffect.removeBackgroundEffect(self.winId())

    def hide_from_alt_tab(self):
        if sys.platform == "win32":
            import ctypes

            hwnd = self.winId()
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            user32 = ctypes.windll.user32
            current_style = user32.GetWindowLongPtrA(hwnd, GWL_EXSTYLE)
            new_style = (current_style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
            user32.SetWindowLongPtrA(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0023)

    def wheelEvent(self, event: QWheelEvent):
        if event.phase() == Qt.ScrollPhase.ScrollBegin:
            self.on_settings()
            event.accept()
        elif event.phase() == Qt.ScrollPhase.ScrollEnd:
            event.accept()
        elif event.phase() == Qt.ScrollPhase.ScrollUpdate:
            event.accept()
        elif event.phase() == Qt.ScrollPhase.ScrollMomentum:
            event.accept()
        else:  # hopefully a working fallback for devices that don't support scroll phases (mice, etc)
            self.on_settings()
            event.accept()

    def eventFilter(self, obj, event: QEvent):
        if (
            event.type() == QEvent.Type.MouseButtonPress
            or event.type() == QEvent.Type.MouseButtonDblClick
        ):
            if not self.mouseOverSlider:
                self.onMouseDown(event)
        elif event.type() == QEvent.Type.MouseButtonRelease:
            if not self.mouseOverSlider:
                self.onMouseUp(event)
        if event.type() == QEvent.Type.Close:
            self.state = "closing"
        return False

    def onMouseDown(self, event):
        self.grabMouse()
        self.velX = 0
        self.velY = 0

        cursorPos = QCursor.pos()
        self.mouseOffsetX = self.posX - cursorPos.x()
        self.mouseOffsetY = self.posY - cursorPos.y()

        self.mouseSamples.clear()
        self.record_mouse_sample()

        if not self.physics_timer.isActive():
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start()
        self.mouseDown = True

    def onMouseUp(self, event):
        self.releaseMouse()

        if self.mouseDown:
            self.mouseDown = False
            self.velX = 0
            self.velY = 0

            self.record_mouse_sample()

            if len(self.mouseSamples) < 2:  # you need at least 2 samples
                return

            oldest = self.mouseSamples[0]
            newest = self.mouseSamples[-1]
            elapsed_time = newest[2] - oldest[2]

            if elapsed_time <= 0:  # make sure elapsed time is positive
                return

            self.velX = (newest[0] - oldest[0]) / elapsed_time * THROW_POWER / 100
            self.velY = (newest[1] - oldest[1]) / elapsed_time * THROW_POWER / 100

    def on_gravity_change(self, value):
        global GRAVITY
        if value == 0:
            GRAVITY = 0
        GRAVITY = value / 100

    def on_bounciness_change(self, value):
        global BOUNCE_FACTOR
        if value == 0:
            BOUNCE_FACTOR = 0
        BOUNCE_FACTOR = value / 100

    def on_friction_change(self, value):
        global FRICTION
        if value == 0:
            FRICTION = 0
        FRICTION = value / 100

    def on_throw_factor_change(self, value):
        global THROW_POWER
        if value == 0:
            THROW_POWER = 0
        THROW_POWER = value / 100

    def on_pop_factor_change(self, value):
        global POP_FACTOR
        if value == 0:
            POP_FACTOR = 0
        POP_FACTOR = value / 100

    def on_blur_changed(self, value):
        if value == 0:
            self.setAcrylicEffectEnabled(False, 0.8)
        elif value == 1:
            self.setAcrylicEffectEnabled(True)
        else:
            self.setAcrylicEffectEnabled(False, 1)

        # 0 = default
        # 1 = blurred
        # 2 = solid

    class BetterSlider(QSlider):
        """A slider without scroll input.

        Args:
            QSlider (_type_): _description_
        """

        def wheelEvent(self, event: QWheelEvent):
            event.ignore()

        def enterEvent(self, event: QEnterEvent) -> None:
            self.parent().mouseOverSlider = True  # type: ignore
            event.accept()

        def leaveEvent(self, event: QEvent) -> None:
            self.parent().mouseOverSlider = False  # type: ignore
            event.accept()

    def create_layout(self):
        self.new_layout = QVBoxLayout()

        self.gravity_layout = QVBoxLayout()
        self.gravity_layout.setContentsMargins(0, 0, 0, 30)
        self.gravity = self.BetterSlider(Qt.Orientation.Horizontal)
        self.gravity.setMinimum(0)
        self.gravity.setMaximum(3000)
        self.gravity.setValue(int(GRAVITY * 100))
        self.gravity.valueChanged.connect(self.on_gravity_change)
        self.gravity_layout.addWidget(self.gravity)

        self.gravity_label = QLabel("Gravity")

        self.gravity_layout.addWidget(self.gravity_label)

        self.new_layout.addLayout(self.gravity_layout)

        self.bounciness_layout = QVBoxLayout()
        self.bounciness_layout.setContentsMargins(0, 0, 0, 30)
        self.bounciness = self.BetterSlider(Qt.Orientation.Horizontal)
        self.bounciness.setMinimum(0)
        self.bounciness.setMaximum(100)
        self.bounciness.setValue(int(BOUNCE_FACTOR * 100))
        self.bounciness.valueChanged.connect(self.on_bounciness_change)
        self.bounciness_layout.addWidget(self.bounciness)

        self.bounciness_label = QLabel("Bounciness")
        self.bounciness_layout.addWidget(self.bounciness_label)

        self.new_layout.addLayout(self.bounciness_layout)

        self.friction_layout = QVBoxLayout()
        self.friction_layout.setContentsMargins(0, 0, 0, 30)
        self.friction = self.BetterSlider(Qt.Orientation.Horizontal)
        self.friction.setMinimum(0)
        self.friction.setMaximum(200)
        self.friction.setValue(int(FRICTION * 100))
        self.friction.valueChanged.connect(self.on_friction_change)
        self.friction_layout.addWidget(self.friction)

        self.friction_label = QLabel("Friction")
        self.friction_layout.addWidget(self.friction_label)

        self.new_layout.addLayout(self.friction_layout)

        self.throw_layout = QVBoxLayout()
        self.throw_layout.setContentsMargins(0, 0, 0, 30)
        self.throw = self.BetterSlider(Qt.Orientation.Horizontal)
        self.throw.setMinimum(0)
        self.throw.setMaximum(300)
        self.throw.setValue(int(THROW_POWER * 100))
        self.throw.valueChanged.connect(self.on_throw_factor_change)
        self.throw_layout.addWidget(self.throw)

        self.throw_label = QLabel("Throw power")
        self.throw_layout.addWidget(self.throw_label)

        self.new_layout.addLayout(self.throw_layout)

        self.blur_layout = QVBoxLayout()
        self.blur_layout.setContentsMargins(0, 0, 0, 30)
        self.blur = QComboBox()
        self.blur.addItem("Unblurred (Default)")
        self.blur.addItem("Blurred (WARNING: Can be laggy)")
        self.blur.addItem("Solid")

        self.blur.currentIndexChanged.connect(self.on_blur_changed)
        self.blur_layout.addWidget(self.blur)

        self.blur_label = QLabel("Blur type")
        self.blur_layout.addWidget(self.blur_label)

        self.new_layout.addLayout(self.blur_layout)

        self.new_layout.setSpacing(10)
        self.setLayout(self.new_layout)

    def show_sliders(self):
        self.gravity.show()
        self.gravity_label.show()
        self.bounciness.show()
        self.bounciness_label.show()
        self.friction.show()
        self.friction_label.show()
        self.throw.show()
        self.throw_label.show()
        self.blur.show()
        self.blur_label.show()

    def hide_sliders(self):
        self.gravity.hide()
        self.gravity_label.hide()
        self.bounciness.hide()
        self.bounciness_label.hide()
        self.friction.hide()
        self.friction_label.hide()
        self.throw.hide()
        self.throw_label.hide()
        self.blur.hide()
        self.blur_label.hide()

    def animate_settings_open(self, center_x, center_y, i: float = 0):
        if i <= 4:
            self.posX = center_x + (100 - i * 100) / 2
            self.posY = center_y + (100 - i * 100) / 2
            self.setFixedSize(int(100 + i * 100), (int(100 + i * 100)))

            current_time = time.perf_counter()
            delta_time = current_time - self.last_animation_time
            self.last_animation_time = current_time

            QTimer.singleShot(
                int(1000 / refresh_rate),
                lambda: self.animate_settings_open(
                    center_x, center_y, i + (delta_time * 7.5)
                ),
            )
        else:
            self.setFixedSize(500, 500)
            self.state = "settings"

    def animate_settings_close(self, center_x, center_y, i: float = 0):
        if i < 4:
            self.mouseOverSlider = False
            self.posX = center_x - (int(500 - i * 100)) / 2
            self.posY = center_y - (int(500 - i * 100) / 2)
            self.setFixedSize(int(500 - i * 100), (int(500 - i * 100)))

            current_time = time.perf_counter()
            delta_time = current_time - self.last_animation_time
            self.last_animation_time = current_time

            QTimer.singleShot(
                int(1000 / refresh_rate),
                lambda: self.animate_settings_close(
                    center_x, center_y, i + (delta_time * 7.5)
                ),
            )
        else:
            self.hide_sliders()
            self.setFixedSize(100, 100)
            self.state = "loop"

    def on_settings(self, i=1):
        self.onMouseUp(False)
        self.velX = 0
        self.velY = 0

        if not self.physics_timer.isActive():
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start()

        if self.state == "loop":
            self.state = "opening settings"
            center_x = (self.posX + self.width() // 2) - 100
            center_y = (self.posY + self.height() // 2) - 100
            self.show_sliders()
            self.last_animation_time = time.perf_counter()
            self.animate_settings_open(center_x=center_x, center_y=center_y)

        elif self.state == "settings":
            self.state = "closing settings"
            center_x = self.posX + self.width() // 2
            center_y = self.posY + self.height() // 2
            self.last_animation_time = time.perf_counter()
            self.animate_settings_close(center_x=center_x, center_y=center_y)

    def spawn_animation(self, i: float = 0.01):
        self.state = "spawn_animation"
        cursorPos = QCursor.pos()
        center_x = (
            cursorPos.x() - 50
        )  # subtracting 50, as this is half of the width of the window (center it instead of top left)
        center_y = cursorPos.y() - 50

        self.move(
            int((center_x + 50) - (i * 100) / 2), int((center_y + 50) - (i * 100) / 2)
        )
        self.setFixedSize(int(i * 100), int(i * 100))

        current_time = time.perf_counter()
        delta_time = current_time - self.last_animation_time
        self.last_animation_time = current_time

        if i >= 1:
            i = 1
            self.setFixedSize(100, 100)
            self.posX: float = self.x()
            self.posY: float = self.y()
            self.state = "loop"
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start(int(1000 / refresh_rate))
        else:
            QTimer.singleShot(
                int(1000 / refresh_rate),
                lambda: self.spawn_animation(i + (delta_time * 2)),
            )

    def screen_changed(self, screen: QScreen):
        global refresh_rate
        refresh_rate = screen.refreshRate()
        self.physics_timer.setInterval(int(1000 / refresh_rate))
        self.geo = screen.availableGeometry()

    def check_window_collision(self) -> bool:
        if not self.mouseDown:
            furthestLeft = self.geo.left()
            furthestUp = self.geo.top()
            width = self.geo.right() - self.width()
            height = self.geo.bottom() - self.height()
            posX = self.posX
            posY = self.posY
            oldVelX = self.velX
            oldVelY = self.velY
            didHitH = False
            didHitV = False

            if posX < furthestLeft:
                distance = (posX - furthestLeft) / POP_FACTOR
                self.velX = (-self.velX * BOUNCE_FACTOR) + distance
                posX = furthestLeft
                didHitH = True
            elif posX > width:
                distance = (posX - width) / POP_FACTOR
                self.velX = (-self.velX * BOUNCE_FACTOR) + distance
                didHitH = True
                posX = width

            if posY > height:
                distance = (posY - height) / POP_FACTOR
                self.velY = (-self.velY * BOUNCE_FACTOR) + distance
                didHitV = True
                posY = height
                if abs(self.velY) < 0.1:
                    self.velY = 0
            elif posY < furthestUp:
                distance = (posY - furthestUp) / POP_FACTOR
                self.velY = (-self.velY * BOUNCE_FACTOR) + distance
                didHitV = True
                posY = furthestUp
                if abs(self.velY) < 0.1:
                    self.velY = 0

            if not self.wasMouseDown:
                if didHitH:
                    self.velX = -oldVelX * BOUNCE_FACTOR
                if didHitV:
                    if abs(oldVelY) < 1:
                        self.velY = 0
                    else:
                        self.velY = -oldVelY * BOUNCE_FACTOR

            self.posX = posX
            self.posY = posY
            return posY == height
        return False

    def record_mouse_sample(self):
        cursorPos = QCursor.pos()
        self.mouseSamples.append((cursorPos.x(), cursorPos.y(), time.perf_counter()))

        while self.mouseSamples[-1][2] - self.mouseSamples[0][2] > 0.08:
            self.mouseSamples.popleft()

    def update_physics(self):
        if self.state == "closing":
            QApplication.quit()
            return

        current_time = time.perf_counter()
        delta_time = min(current_time - self.last_physics_time, 0.05)
        self.last_physics_time = current_time

        if self.mouseDown:
            cursorPos = QCursor.pos()
            cursorX = cursorPos.x()
            cursorY = cursorPos.y()

            self.wasMouseDown = True

            self.posX = cursorX + self.mouseOffsetX
            self.posY = cursorY + self.mouseOffsetY

            self.record_mouse_sample()
        else:
            if self.state == "loop":
                self.velY += GRAVITY * delta_time
                self.velX -= self.velX * FRICTION * delta_time
                self.posX += self.velX * delta_time * 60  # normalize to 60fps
                self.posY += self.velY * delta_time * 60  # because im lazy

        is_grounded = False

        if self.state == "loop":
            if not self.mouseDown:
                if abs(self.velX) < 0.025:  # stop tiny velocities
                    self.velX = 0
                is_grounded = self.check_window_collision()
                self.wasMouseDown = False
        if not (
            self.x() == int(self.posX) and self.y() == int(self.posY)
        ):  # optimization to prevent redrawing EVERY SINGLE FRAME even if it hasn't moved
            self.move(int(self.posX), int(self.posY))

        if (
            self.velX == 0
            and self.velY == 0
            and not self.mouseDown
            and (
                self.state == "loop"
                and (is_grounded or GRAVITY == 0)  # if stopped in loop
                or self.state
                == "settings"  # or just in settings (no physics so if mouse is down its stopped)
            )
        ):
            self.physics_timer.stop()  # If truly and utterly idle, stop the physics


if __name__ == "__main__":
    app = QApplication(sys.argv)
    refresh_rate = app.primaryScreen().refreshRate()

    wins: list[Window] = []
    for _ in range(1):  # change this number to have different number of windows
        wins.append(Window())
    for win in wins:
        win.show()
        win.installEventFilter(win)
    app.exec()
