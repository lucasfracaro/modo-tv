"""Renderiza cada página da GUI com um status falso (sem tocar no sistema).

Uso: QT_QPA_PLATFORM=offscreen python3 tests/render_pages.py /tmp/saida [LxA ...]

Sem tamanhos, usa 1280x760. Sai com erro se o QML emitir avisos.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Fusion")

from PySide6.QtCore import QObject, QTimer, QUrl, QtMsgType, qInstallMessageHandler  # noqa: E402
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
    "autologin_others": [{"file": "/etc/sddm.conf", "session": "plasma", "user": ""}],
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
sizes = [tuple(int(v) for v in arg.lower().split("x")) for arg in sys.argv[2:]] or [(1280, 760)]
warnings: list[str] = []


def on_message(kind, _context, text):
    if kind != QtMsgType.QtDebugMsg:
        warnings.append(text)
        print(text, file=sys.stderr)


qInstallMessageHandler(on_message)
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
backend._report = "# Diagnóstico do Modo TV\n\n- Plasma: 6.8.3\n- Sessão: wayland"
backend.reportChanged.emit()

pages = ["inicio", "instalar", "ao-ligar", "atalhos", "diagnostico", "desfazer"]
shots = [(size, i) for size in sizes for i in range(len(pages))]
state = {"n": 0}


def name(size, i):
    prefix = "" if sizes == [(1280, 760)] else f"{size[0]}x{size[1]}-"
    return out / f"{prefix}{i}-{pages[i]}.png"


def step():
    n = state["n"]
    if n > 0:
        win.grabWindow().save(str(name(*shots[n - 1])))
    if n >= len(shots):
        backend.message.emit("Atalhos prontos. Eles aparecem na tela inicial do Bigscreen.", False)
        QTimer.singleShot(600, lambda: (win.grabWindow().save(str(out / "toast.png")), app.quit()))
        return
    (w, h), i = shots[n]
    win.setProperty("width", w)
    win.setProperty("height", h)
    nav.setProperty("currentIndex", i)
    state["n"] += 1
    QTimer.singleShot(500, step)


QTimer.singleShot(800, step)
app.exec()
print("capturas em", out)
sys.exit(1 if warnings else 0)
