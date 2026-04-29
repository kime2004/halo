from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QLineEdit, QVBoxLayout

from halo_app.core.models import DEFAULT_DISPLAY_NAME, Faction, Identity, ResonanceLevel
from halo_app.ui.check_box import RitualCheckBox
from halo_app.ui.faction_selector import FactionSelector
from halo_app.ui.resonance_selector import ResonanceSelector
from halo_app.ui.theme import RESONANCE_HELP, RESONANCE_LABELS, ui_font_family_css
from halo_app.ui.windowing import configure_settings_window


class SettingsDialog(QDialog):
    def __init__(self, identity: Identity) -> None:
        super().__init__()
        self.setWindowTitle("광륜")
        configure_settings_window(self)
        self.setStyleSheet(
            f"""
            QDialog {{
                background: #0D1117;
                color: #F3EDD8;
                font-family: {ui_font_family_css()};
            }}
            QLabel#title {{
                color: #FFF1B8;
                font-size: 17px;
                font-weight: 600;
            }}
            QLabel#fieldLabel {{
                color: #D6CEB8;
                font-size: 13px;
                font-weight: 500;
            }}
            QLabel#help {{
                color: #847D70;
                font-size: 11px;
                font-weight: 500;
                line-height: 145%;
            }}
            QLineEdit {{
                background: rgba(18, 24, 30, 235);
                border: 1px solid rgba(242, 235, 210, 48);
                border-radius: 13px;
                color: #F5EFD9;
                font-size: 13px;
                font-weight: 500;
                padding: 10px 12px;
                selection-background-color: #D7B84D;
            }}
            QLineEdit:focus {{
                border: 1px solid rgba(242, 201, 76, 190);
            }}
            QPushButton {{
                font-size: 13px;
                font-weight: 600;
                min-height: 30px;
                padding: 5px 14px;
            }}
            """
        )

        title = QLabel("광륜")
        title.setObjectName("title")

        self._name = QLineEdit(identity.name)
        self._faction_selector = FactionSelector(identity.factions)
        self._resonance_selector = ResonanceSelector(identity.resonance_level)
        self._reduced_motion = RitualCheckBox("움직임 줄이기")
        self._reduced_motion.setChecked(identity.reduced_motion)

        name_label = QLabel("이름")
        name_label.setObjectName("fieldLabel")
        faction_label = QLabel("율회")
        faction_label.setObjectName("fieldLabel")
        resonance_label = QLabel("공명 수준")
        resonance_label.setObjectName("fieldLabel")
        self._resonance_help = QLabel()
        self._resonance_help.setObjectName("help")
        self._resonance_help.setWordWrap(True)
        self._resonance_help.setMinimumHeight(34)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self._save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        self._save_button.setText("저장")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._faction_selector.changed.connect(self._sync_button_state)
        self._resonance_selector.changed.connect(self._sync_resonance_help)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addSpacing(4)
        layout.addWidget(name_label)
        layout.addWidget(self._name)
        layout.addWidget(faction_label)
        layout.addWidget(self._faction_selector)
        layout.addWidget(resonance_label)
        layout.addWidget(self._resonance_selector)
        layout.addWidget(self._resonance_help)
        layout.addWidget(self._reduced_motion)
        layout.addSpacing(4)
        layout.addWidget(buttons)
        layout.setAlignment(buttons, Qt.AlignmentFlag.AlignRight)
        self._sync_button_state()
        self._sync_resonance_help()

    def name(self) -> str:
        return self._name.text().strip() or DEFAULT_DISPLAY_NAME

    def factions(self) -> tuple[Faction, ...]:
        return self._faction_selector.factions()

    def resonance_level(self) -> ResonanceLevel:
        return self._resonance_selector.value()

    def reduced_motion(self) -> bool:
        return self._reduced_motion.isChecked()

    def _sync_button_state(self, *_args: object) -> None:
        self._save_button.setEnabled(self._faction_selector.has_selection())

    def _sync_resonance_help(self) -> None:
        level = self._resonance_selector.value()
        self._resonance_help.setText(f"{RESONANCE_LABELS[level]}: {RESONANCE_HELP[level]}")
