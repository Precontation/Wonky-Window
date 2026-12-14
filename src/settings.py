from PySide6.QtWidgets import (
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
    QComboBox,
    QCheckBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QWheelEvent


class SettingsPanel(QWidget):
    """The main settings panel and layout, along with some helper functions"""

    def __init__(self, parent):
        super().__init__()
        self.main_layout = QVBoxLayout()
        self.main_layout.setSpacing(10)
        self.setLayout(self.main_layout)
        self.setParent(parent)

    def create_slider(
        self,
        label_text: str,
        minimum: int,
        maximum: int,
        current: float,
        tooltip: str | None,
    ) -> QSlider:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 30)

        slider = BetterSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(minimum)
        slider.setMaximum(maximum)
        slider.setValue(int(current * 100))
        layout.addWidget(slider)

        label = QLabel(label_text)

        layout.addWidget(label)

        if tooltip:
            slider.setToolTip(tooltip)
            label.setToolTip(tooltip)

        self.main_layout.addLayout(layout)
        return slider

    def create_combo_box(
        self, label_text: str, items: list[str], current_index: int, tooltip: str | None
    ) -> QComboBox:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 30)
        combo_box = QComboBox()
        combo_box.addItems(items)
        combo_box.setCurrentIndex(current_index)

        layout.addWidget(combo_box)

        label = QLabel(label_text)
        layout.addWidget(label)

        if tooltip:
            combo_box.setToolTip(tooltip)
            label.setToolTip(tooltip)

        self.main_layout.addLayout(layout)
        return combo_box

    def create_check_box(
        self, label_text: str, current: bool, tooltip: str | None
    ) -> QCheckBox:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 30)
        check_box = QCheckBox()
        check_box.setChecked(current)

        layout.addWidget(check_box)

        label = QLabel(label_text)
        layout.addWidget(label)

        if tooltip:
            label.setToolTip(tooltip)
            check_box.setToolTip(tooltip)

        self.main_layout.addLayout(layout)
        return check_box


class BetterSlider(QSlider):
    """A slider without scroll input.

    Args:
        QSlider (_type_): _description_
    """

    def wheelEvent(self, event: QWheelEvent):
        event.ignore()
