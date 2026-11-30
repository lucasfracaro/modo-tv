"""Renderiza cada página da GUI com um status falso (sem tocar no sistema).

Uso: QT_QPA_PLATFORM=offscreen python3 tests/render_pages.py /tmp/saida
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Fusion")

from PySide6.QtCore import QObject, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402,F401

from modotv import system  # noqa: E402
from modotv.backend import Backend  # noqa: E402

FAKE = {
    "plasma": "6.8.3",
    "session": {"type": "wayland", "desktop": "KDE", "runtime_dir": True, "dbus": True},
    "shell": "desktop",
    "dm": "plasmalogin",
    "dm_supported": True,
    "boot_mode": "desktop",
    "autologin_ours": {},
    "autologin_others": [],
    "autologin_disabled": [],
    "bigscreen_session": "plasma-bigscreen-wayland.desktop",
    "swap_session": "/usr/bin/plasma-bigscreen-swap-session",
    "inputhandler": False,
    "controllers": ["Microsoft Xbox Wireless Controller"],
    "packages": [
        {**p, "version": v, "installed": bool(v), "available": True}
        for p, v in zip(system.PACKAGES, ["6.8.3-1", "", "1.0.0.81-1", "", ""], strict=True)
    ],
    "launchers": ["steam"],
    "autostart": False,
}

out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/modo-tv-shots")
out.mkdir(parents=True, exist_ok=True)

app = QGuiApplication([])
backend = Backend()
backend.refresh = lambda: backend._set_status(FAKE)  # não consulta o sistema
engine = QQmlApplicationEngine()
engine.setInitialProperties({"backend": backend, "startFullScreen": False})
engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parent.parent / "qml" / "Main.qml")))
assert engine.rootObjects(), "QML não carregou"
win = engine.rootObjects()[0]
nav = win.findChild(QObject, "nav")
backend.refresh()
backend._append("$ pkexec modotv-root-helper install plasma-bigscreen")

pages = ["inicio", "instalar", "ao-ligar", "atalhos", "diagnostico", "desfazer"]
state = {"i": 0}


def step():
    i = state["i"]
    if i > 0:
        win.grabWindow().save(str(out / f"{i - 1}-{pages[i - 1]}.png"))
    if i >= len(pages):
        backend.message.emit("Atalhos prontos. Eles aparecem na tela inicial do Bigscreen.", False)
        QTimer.singleShot(600, lambda: (win.grabWindow().save(str(out / "toast.png")), app.quit()))
        return
    nav.setProperty("currentIndex", i)
    if i == 4:
        backend._report = "# Diagnóstico do Modo TV\n\n- Plasma: 6.8.3\n- Sessão: wayland"
        backend.reportChanged.emit()
    state["i"] += 1
    QTimer.singleShot(700, step)


QTimer.singleShot(800, step)
app.exec()
print("capturas em", out)
