# SPDX-License-Identifier: GPL-3.0-or-later
"""Modo TV: configurador do Plasma Bigscreen para usar o PC na TV só com controle.

Uso:
  modo-tv                      abre a interface gráfica
  modo-tv --simular            abre a interface em modo simulação (não altera nada)
  modo-tv --tela-cheia         abre em tela cheia (padrão quando já está no modo TV)
  modo-tv --trocar tv|desktop|alternar [--aguardar N] [--simular]
  modo-tv --diagnostico        imprime o relatório de diagnóstico
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import system


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="modo-tv", description="Configurador do Modo TV (Plasma Bigscreen)")
    parser.add_argument("--simular", action="store_true", help="mostra o que seria feito, sem alterar nada")
    parser.add_argument("--trocar", choices=["tv", "desktop", "alternar"], help="troca a interface sem abrir janela")
    parser.add_argument("--aguardar", type=float, default=0, help="segundos de espera antes de trocar (autostart)")
    parser.add_argument("--diagnostico", action="store_true", help="imprime o diagnóstico e sai")
    parser.add_argument("--tela-cheia", action="store_true", help="abre a janela em tela cheia")
    parser.add_argument("--captura", metavar="PNG", help=argparse.SUPPRESS)  # usado nos testes
    return parser.parse_args(argv)


def cli_switch(args: argparse.Namespace) -> int:
    if args.aguardar > 0:
        time.sleep(min(args.aguardar, 60))
    result = system.switch(args.trocar, dry_run=args.simular)
    print(result.text())
    if not result.ok:
        notify("Modo TV", result.errors[0])
    return 0 if result.ok else 1


def notify(title: str, body: str) -> None:
    if os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        system.run(["notify-send", "-a", "Modo TV", title, body], timeout=3)


def gui(args: argparse.Namespace) -> int:
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE") and "KDE" not in os.environ.get("XDG_CURRENT_DESKTOP", ""):
        os.environ["QT_QUICK_CONTROLS_STYLE"] = "Fusion"

    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow  # noqa: F401 - registra o tipo da janela

    from .backend import Backend

    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("modo-tv")
    app.setApplicationDisplayName("Modo TV")
    app.setDesktopFileName("modo-tv")
    app.setWindowIcon(QIcon.fromTheme("video-television"))

    backend = Backend(dry_run=args.simular)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({
        "backend": backend,
        "startFullScreen": bool(args.tela_cheia or system.current_shell() == "tv"),
    })
    qml = Path(__file__).resolve().parent.parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml)))
    if not engine.rootObjects():
        print("erro: não foi possível carregar a interface", file=sys.stderr)
        return 1
    backend.refresh()

    if args.captura:
        window = engine.rootObjects()[0]

        def grab():
            try:
                window.grabWindow().save(args.captura)
            finally:
                app.quit()

        QTimer.singleShot(2500, grab)
    return app.exec()


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.diagnostico:
        print(system.diagnostic_report())
        sys.exit(0)
    if args.trocar:
        sys.exit(cli_switch(args))
    sys.exit(gui(args))


if __name__ == "__main__":
    main()
