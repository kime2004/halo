from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QColor
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from halo_app.application.state import HaloSessionState
from halo_app.core.models import Faction, Identity, ResonanceLevel
from halo_app.ui.halo_widget import HaloWidget
from halo_app.ui.icons import app_icon, tray_icon
from halo_app.ui.onboarding import OnboardingDialog
from halo_app.ui.presenter import halo_render_states
from halo_app.ui.settings import SettingsDialog
from halo_app.ui.windowing import HALO_WINDOW_START, show_or_raise


@dataclass(frozen=True)
class IdentityDraft:
    name: str
    factions: tuple[Faction, ...]
    resonance_level: ResonanceLevel
    reduced_motion: bool


class DesktopShell:
    """Qt presentation shell; it displays state and collects user intent."""

    def __init__(
        self,
        app: QApplication,
        *,
        on_settings_requested: Callable[[], None],
    ) -> None:
        self._app = app
        self._on_settings_requested = on_settings_requested
        self.widget = HaloWidget()
        self.widget.setWindowIcon(app_icon())
        self.widget.move(*HALO_WINDOW_START)
        self._show_action: QAction | None = None
        self._hide_action: QAction | None = None
        self._tray_icon_color = ""
        self._settings_dialog: SettingsDialog | None = None
        self.widget.settingsRequested.connect(self._on_settings_requested)
        self.tray = self._create_tray()

    def show(self) -> None:
        self.widget.show()
        self.tray.show()

    def render(self, state: HaloSessionState) -> None:
        self.widget.set_reduced_motion(state.identity.reduced_motion)
        self.widget.set_halos(halo_render_states(state))
        self._set_tray_icon_color(state.local_signal.halo_color if state.local_signal else "#FFD700")
        self.tray.setToolTip("Halo")

    def request_onboarding(self) -> IdentityDraft | None:
        dialog = OnboardingDialog()
        dialog.setWindowIcon(app_icon())
        if dialog.exec() != dialog.DialogCode.Accepted:
            return None
        return IdentityDraft(
            name=dialog.name(),
            factions=dialog.factions(),
            resonance_level=ResonanceLevel.PUBLIC,
            reduced_motion=False,
        )

    def show_settings(self, identity: Identity, on_accepted: Callable[[IdentityDraft], None]) -> None:
        if self._settings_dialog is not None:
            show_or_raise(self._settings_dialog)
            return

        dialog = SettingsDialog(identity)
        dialog.setWindowIcon(app_icon())
        dialog.setModal(False)
        dialog.setWindowModality(Qt.WindowModality.NonModal)
        self._settings_dialog = dialog

        def finish(result: int) -> None:
            if result == int(dialog.DialogCode.Accepted):
                on_accepted(
                    IdentityDraft(
                        name=dialog.name(),
                        factions=dialog.factions(),
                        resonance_level=dialog.resonance_level(),
                        reduced_motion=dialog.reduced_motion(),
                    )
                )
            if self._settings_dialog is dialog:
                self._settings_dialog = None
            dialog.deleteLater()

        dialog.finished.connect(finish)
        show_or_raise(dialog)

    def _create_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(tray_icon(), self._app)
        menu = QMenu()
        self._show_action = menu.addAction("광륜 보이기")
        self._hide_action = menu.addAction("광륜 숨기기")
        menu.addSeparator()
        settings_action = menu.addAction("설정")
        menu.addSeparator()
        quit_action = menu.addAction("종료")

        self._show_action.triggered.connect(lambda _checked=False: self._show_halo())
        self._hide_action.triggered.connect(lambda _checked=False: self._hide_halo())
        settings_action.triggered.connect(lambda _checked=False: self._on_settings_requested())
        quit_action.triggered.connect(self._app.quit)
        menu.aboutToShow.connect(self._sync_visibility_actions)
        tray.activated.connect(self._on_tray_activated)
        tray.setContextMenu(menu)
        tray.setToolTip("Halo")
        self._sync_visibility_actions()
        return tray

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason != QSystemTrayIcon.ActivationReason.Trigger:
            return
        if self.widget.isVisible():
            self._hide_halo()
        else:
            self._show_halo()

    def _show_halo(self) -> None:
        show_or_raise(self.widget)
        self._sync_visibility_actions()

    def _hide_halo(self) -> None:
        self.widget.hide()
        self._sync_visibility_actions()

    def _sync_visibility_actions(self) -> None:
        if self._show_action is None or self._hide_action is None:
            return
        is_visible = self.widget.isVisible()
        self._show_action.setVisible(not is_visible)
        self._hide_action.setVisible(is_visible)

    def _set_tray_icon_color(self, color: str) -> None:
        icon_color = QColor(color)
        if not icon_color.isValid():
            icon_color = QColor("#FFD700")

        normalized = icon_color.name()
        if normalized == self._tray_icon_color:
            return

        self._tray_icon_color = normalized
        self.tray.setIcon(tray_icon(icon_color))
