# region Imports

import sys
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QVBoxLayout,
    QWidget,
    QSlider,
)
from PySide6.QtGui import QCursor, QScreen, QWheelEvent
from PySide6.QtCore import QPoint, QTimer, QEvent, Qt
from qframelesswindow import AcrylicWindow
import time
import os
from collections import deque
from settings import SettingsPanel
from physics import PhysicsConfig, WindowPhysics, Bounds
from visual import VisualConfig, WindowEffects
from enum import Enum, auto

# endregion

if sys.platform == "linux":
    os.environ.setdefault(
        "QT_QPA_PLATFORM", "xcb"
    )  # linux is goofy, still really bad but force x11 because wayland just fully doesnt work


class WindowState(Enum):
    LOOP = auto()
    SETTINGS = auto()
    SPAWN_ANIMATION = auto()
    SETTINGS_ANIMATION = auto()
    CLOSING = auto()


class Window(AcrylicWindow):
    # region Initialization
    def __init__(self):
        # basic setup stuff
        super().__init__()

        self.setWindowTitle("Wonky Window")

        self.physics_conf = PhysicsConfig()
        self.physics = WindowPhysics(self.physics_conf)

        self.visual_conf = VisualConfig()
        self.window_effects = WindowEffects(self)
        self.window_effects.set_acrylic_enabled(False, 0.8)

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

        self.refresh_rate = app.primaryScreen().refreshRate()

        self.mouse_samples: deque[tuple[int, int, float]] = (
            deque()
        )  # time-limited deque of pos x, pos y, and timestamp

        self.is_dragging: bool = False
        self.just_released_drag = False

        self.physics_timer = QTimer()
        self.physics_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.physics_timer.timeout.connect(self.update_physics)

        # spawning position
        cursor_pos = QCursor.pos()
        center_x: int = (
            cursor_pos.x() - 50
        )  # subtracting 50, as this is half of the width of the window (center it instead of top left)
        center_y: int = cursor_pos.y() - 50

        self.move(center_x, center_y)
        self.physics.pos_x = center_x
        self.physics.pos_y = center_y

        window = self.windowHandle()
        if not window is None:
            window.setObjectName("mainWindow")
            window.screenChanged.connect(self.screen_changed)

        self.screen_changed(self.screen())

        self.state: WindowState = WindowState.SPAWN_ANIMATION

        self.settings = self.create_settings()
        self.main_layout = QVBoxLayout()
        self.setLayout(self.main_layout)
        self.main_layout.addWidget(self.settings)
        self.settings.hide()

        self.last_animation_time = time.perf_counter()

        # start the spawning anim!
        self.spawn_animation()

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

    # endregion

    # region Input
    # region Event Handlers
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
        pos = QCursor.pos()
        if (
            event.type() == QEvent.Type.MouseButtonPress
            or event.type() == QEvent.Type.MouseButtonDblClick
        ):
            if not self.mouse_over_settings(pos):
                self.on_mouse_down(event)
        elif event.type() == QEvent.Type.MouseButtonRelease:
            if self.is_dragging:
                self.on_mouse_up(event)
        if event.type() == QEvent.Type.Close:
            self.state = WindowState.CLOSING
        return False

    # endregion

    # region Dragging
    def on_mouse_down(self, event):
        if not self.can_interact():
            return  # If resizing or something dont allow dragging; it breaks

        if not self.physics_timer.isActive():
            # Reset position if restarting physics for if the user dragged
            # Using something like AltDrag, Linux shenanegains, etc
            self.physics.pos_x = self.x()
            self.physics.pos_y = self.y()

        self.grabMouse()
        self.physics.reset_velocity()

        cursor_pos = QCursor.pos()
        self.mouse_offset_x = self.physics.pos_x - cursor_pos.x()
        self.mouse_offset_y = self.physics.pos_y - cursor_pos.y()

        self.mouse_samples.clear()
        self.record_mouse_sample()

        if not self.physics_timer.isActive():
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start()
        self.is_dragging = True

    def on_mouse_up(self, event):
        self.releaseMouse()

        if self.is_dragging:
            self.just_released_drag = True
            self.is_dragging = False
            self.physics.reset_velocity()

            self.record_mouse_sample()

            if len(self.mouse_samples) < 2:  # you need at least 2 samples
                return

            oldest = self.mouse_samples[0]
            newest = self.mouse_samples[-1]
            elapsed_time = newest[2] - oldest[2]

            self.physics.apply_throw(
                newest[0] - oldest[0], newest[1] - oldest[1], elapsed_time
            )

    def record_mouse_sample(self):
        cursor_pos = QCursor.pos()
        self.mouse_samples.append((cursor_pos.x(), cursor_pos.y(), time.perf_counter()))

        while self.mouse_samples[-1][2] - self.mouse_samples[0][2] > 0.08:
            self.mouse_samples.popleft()

    # endregion

    # region Helpers
    def mouse_over_settings(self, pos: QPoint) -> bool:
        widget = QApplication.widgetAt(pos)
        return isinstance(widget, (QSlider, QComboBox, QCheckBox))

    def can_interact(self) -> bool:
        return self.state in (WindowState.LOOP, WindowState.SETTINGS)

    # endregion
    # endregion

    # region Settings
    def on_blur_changed(self, value: bool):
        self.visual_conf.blurred = value
        self.setAutoFillBackground(False)
        self.window_effects.set_acrylic_enabled(value, 1 if value else 0.8)

    def on_shadow_changed(self, value: bool):
        self.visual_conf.window_shadow = value
        self.window_effects.set_shadow_enabled(value)

    def create_settings(self) -> SettingsPanel:
        settings = SettingsPanel(self.window())

        settings.create_slider(
            "Gravity",
            0,
            3000,
            self.physics_conf.gravity,
            "The downwards pull the window will feel",
        ).valueChanged.connect(
            lambda value: setattr(self.physics_conf, "gravity", value / 100)
        )

        settings.create_slider(
            "Bounciness",
            0,
            100,
            self.physics_conf.bounce_factor,
            "Force retained when bouncing",
        ).valueChanged.connect(
            lambda value: setattr(self.physics_conf, "bounce_factor", value / 100)
        )

        settings.create_slider(
            "Friction",
            0,
            200,
            self.physics_conf.friction,
            "Horizontal drag",
        ).valueChanged.connect(
            lambda value: setattr(self.physics_conf, "friction", value / 100)
        )

        settings.create_slider(
            "Throw Power",
            0,
            200,
            self.physics_conf.throw_power,
            "The force applied to the window when tossed",
        ).valueChanged.connect(
            lambda value: setattr(self.physics_conf, "throw_power", value / 100)
        )

        settings.create_check_box(
            "Blurred (WARNING: Higher resource usage)",
            self.visual_conf.blurred,
            "Give the window a blur at the cost of higher resource usage",
        ).toggled.connect(self.on_blur_changed)

        settings.create_check_box(
            "Window Shadow",
            self.visual_conf.window_shadow,
            "Platform-dependent shadow around the window to help distinguish from the windows behind",
        ).toggled.connect(self.on_shadow_changed)

        return settings

    def prepare_for_settings(self, subtraction: float) -> tuple[float, float]:
        self.state = WindowState.SETTINGS_ANIMATION
        # Reset positions for if the user moved the window
        # In a way other than dragging
        self.physics.pos_x = self.x()
        self.physics.pos_y = self.y()

        center_x = (self.physics.pos_x + self.width() // 2) - subtraction
        center_y = (self.physics.pos_y + self.height() // 2) - subtraction
        self.settings.show()
        self.last_animation_time = time.perf_counter()

        return (center_x, center_y)

    def on_settings(self):
        if not self.can_interact():
            return
        self.on_mouse_up(False)
        self.physics.reset_velocity()

        if not self.physics_timer.isActive():
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start()

        if self.state == WindowState.LOOP:
            center_x, center_y = self.prepare_for_settings(100)
            self.animate_settings_open(center_x=center_x, center_y=center_y)

        elif self.state == WindowState.SETTINGS:
            center_x, center_y = self.prepare_for_settings(0)
            self.animate_settings_close(center_x=center_x, center_y=center_y)

    # endregion

    # region Animations
    def animate_settings_open(self, center_x, center_y, i: float = 0):
        if i <= 4:
            self.physics.pos_x = center_x + (100 - i * 100) / 2
            self.physics.pos_y = center_y + (100 - i * 100) / 2
            self.setFixedSize(int(100 + i * 100), (int(100 + i * 100)))

            current_time = time.perf_counter()
            delta_time = current_time - self.last_animation_time
            self.last_animation_time = current_time

            QTimer.singleShot(
                int(1000 / self.refresh_rate),
                lambda: self.animate_settings_open(
                    center_x, center_y, i + (delta_time * 7.5)
                ),
            )
        else:
            self.setFixedSize(500, 500)
            self.update()
            self.state = WindowState.SETTINGS

    def animate_settings_close(self, center_x, center_y, i: float = 0):
        if i < 4:
            self.physics.pos_x = center_x - (int(500 - i * 100)) / 2
            self.physics.pos_y = center_y - (int(500 - i * 100) / 2)
            self.setFixedSize(int(500 - i * 100), (int(500 - i * 100)))

            current_time = time.perf_counter()
            delta_time = current_time - self.last_animation_time
            self.last_animation_time = current_time

            QTimer.singleShot(
                int(1000 / self.refresh_rate),
                lambda: self.animate_settings_close(
                    center_x, center_y, i + (delta_time * 7.5)
                ),
            )
        else:
            self.settings.hide()
            self.setFixedSize(100, 100)
            self.state = WindowState.LOOP

    def spawn_animation(self, i: float = 0.01):
        self.state = WindowState.SPAWN_ANIMATION
        cursor_pos = QCursor.pos()
        center_x = (
            cursor_pos.x() - 50
        )  # subtracting 50, as this is half of the width of the window (center it instead of top left)
        center_y = cursor_pos.y() - 50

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
            self.physics.pos_x = self.x()
            self.physics.pos_y = self.y()
            self.state = WindowState.LOOP
            self.last_physics_time = time.perf_counter()
            self.physics_timer.start(int(1000 / self.refresh_rate))
        else:
            QTimer.singleShot(
                int(1000 / self.refresh_rate),
                lambda: self.spawn_animation(i + (delta_time * 2)),
            )

    # endregion

    # region Physics
    def should_sleep(self, is_grounded: bool) -> bool:
        if self.is_dragging:
            return False
        if self.state == WindowState.SETTINGS:
            return True
        if self.state != WindowState.LOOP:
            return False
        if not self.physics.is_stationary():
            return False
        return is_grounded or self.physics_conf.gravity == 0

    def screen_changed(self, screen: QScreen):
        self.refresh_rate = screen.refreshRate()
        self.physics_timer.setInterval(int(1000 / self.refresh_rate))
        self.geo = screen.availableGeometry()

    def update_physics(self):
        if self.state == WindowState.CLOSING:
            QApplication.quit()
            return

        current_time = time.perf_counter()
        delta_time = min(current_time - self.last_physics_time, 0.05)
        self.last_physics_time = current_time

        if self.is_dragging:
            cursor_pos = QCursor.pos()
            cursor_x = cursor_pos.x()
            cursor_y = cursor_pos.y()

            self.physics.pos_x = cursor_x + self.mouse_offset_x
            self.physics.pos_y = cursor_y + self.mouse_offset_y

            self.record_mouse_sample()
        else:
            if self.state == WindowState.LOOP:
                self.physics.update(delta_time)

        is_grounded = False

        if self.state == WindowState.LOOP:
            if not self.is_dragging:
                is_grounded = self.physics.check_window_collision(
                    Bounds(
                        self.geo.left(),
                        self.geo.right() - self.width() + 1,
                        self.geo.top(),
                        self.geo.bottom() - self.height() + 1,
                    ),
                    self.just_released_drag,
                )
                self.just_released_drag = False
        if not (
            self.x() == int(self.physics.pos_x) and self.y() == int(self.physics.pos_y)
        ):  # optimization to prevent redrawing EVERY SINGLE FRAME even if it hasn't moved
            self.move(int(self.physics.pos_x), int(self.physics.pos_y))

        if self.should_sleep(is_grounded):
            self.physics_timer.stop()  # If truly and utterly idle, stop the physics

    # endregion


if __name__ == "__main__":
    app = QApplication(sys.argv)

    wins: list[Window] = []
    for _ in range(1):  # change this number to have different number of windows
        wins.append(Window())
    for win in wins:
        win.show()
        win.installEventFilter(win)
    app.exec()
