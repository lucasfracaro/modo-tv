# SPDX-License-Identifier: GPL-3.0-or-later
"""Ponte entre o QML e o módulo system."""

from __future__ import annotations

import shlex
import threading

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot
from PySide6.QtGui import QGuiApplication

from . import system


def failure_summary(lines: list[str], code: int) -> str:
    """Escolhe a linha de saída que melhor explica uma falha."""
    joined = "\n".join(lines).lower()
    if "failed retrieving file" in joined or "returned error: 404" in joined:
        return "a lista de pacotes está desatualizada. Atualize o sistema (sudo pacman -Syu) e tente de novo."
    if "unable to lock database" in joined or "could not lock database" in joined:
        return "outro programa está usando o pacman. Espere ele terminar e tente de novo."
    if "conflicting files" in joined or "conflicting dependencies" in joined or "breaks dependency" in joined:
        return "conflito de pacotes. Atualize o sistema (sudo pacman -Syu) e tente de novo."
    keys = ("error", "erro", "falha", "failed", "not authorized", "modotv-root-helper:", "could not", "unable")
    for line in reversed(lines):
        if any(k in line.lower() for k in keys):
            return line[:160]
    if code in (126, 127):
        return "autorização negada ou cancelada"
    return (lines[-1][:160] if lines else f"código {code}") + " (detalhes em Diagnóstico)"


class Backend(QObject):
    statusChanged = Signal()
    logChanged = Signal()
    busyChanged = Signal()
    dryRunChanged = Signal()
    reportChanged = Signal()
    message = Signal(str, bool)  # texto, é_erro
    _statusReady = Signal(dict)
    _switchDone = Signal(object)

    def __init__(self, dry_run: bool = False, parent: QObject | None = None):
        super().__init__(parent)
        self._status: dict = {}
        self._log = ""
        self._busy = False
        self._dry_run = dry_run
        self._report = ""
        self._queue: list[list[str]] = []
        self._after_queue = None
        self._proc: QProcess | None = None
        self._statusReady.connect(self._set_status)
        self._switchDone.connect(self._after_switch)

    # ----------------------------------------------------------- propriedades
    def _get_status(self) -> dict:
        return self._status

    status = Property("QVariantMap", _get_status, notify=statusChanged)

    def _get_log(self) -> str:
        return self._log

    log = Property(str, _get_log, notify=logChanged)

    def _get_busy(self) -> bool:
        return self._busy

    busy = Property(bool, _get_busy, notify=busyChanged)

    def _get_dry_run(self) -> bool:
        return self._dry_run

    def _set_dry_run(self, value: bool) -> None:
        if value != self._dry_run:
            self._dry_run = value
            self.dryRunChanged.emit()
            self._append("Modo simulação " + ("ligado: nada será alterado." if value else "desligado."))

    dryRun = Property(bool, _get_dry_run, _set_dry_run, notify=dryRunChanged)

    def _get_report(self) -> str:
        return self._report

    report = Property(str, _get_report, notify=reportChanged)

    @Property("QVariantMap", constant=True)
    def bootModes(self) -> dict:
        return dict(system.BOOT_MODES)

    # ---------------------------------------------------------------- interno
    def _append(self, text: str) -> None:
        if not text:
            return
        self._log = (self._log + "\n" + text).strip()[-20000:]
        self.logChanged.emit()

    def _set_busy(self, value: bool) -> None:
        if value != self._busy:
            self._busy = value
            self.busyChanged.emit()

    def _set_status(self, status: dict) -> None:
        self._status = status
        self.statusChanged.emit()
        self._set_busy(bool(self._proc))

    def _report_result(self, result: system.Result, success_msg: str) -> None:
        self._append(result.text())
        if result.ok:
            self.message.emit(success_msg, False)
        else:
            self.message.emit(result.errors[0] if result.errors else "Algo deu errado.", True)

    def _run_queue(self, cmds: list[list[str]], after=None) -> None:
        """Roda comandos (pkexec) um após o outro, sem travar a interface."""
        if self._dry_run:
            for cmd in cmds:
                self._append("[simulação] " + shlex.join(cmd))
            if after:
                after(True)
            return
        if self._proc:
            self.message.emit("Espere a tarefa atual terminar.", True)
            return
        self._queue = list(cmds)
        self._after_queue = after
        self._set_busy(True)
        self._next_in_queue()

    def _next_in_queue(self) -> None:
        if not self._queue:
            self._proc = None
            after, self._after_queue = self._after_queue, None
            if after:
                after(True)
            self.refresh()
            return
        cmd = self._queue.pop(0)
        self._append("$ " + shlex.join(cmd))
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        self._proc_output = []

        def on_output():
            text = bytes(proc.readAllStandardOutput()).decode(errors="replace").rstrip()
            self._proc_output += [ln.strip() for ln in text.splitlines() if ln.strip()]
            self._append(text)

        proc.readyReadStandardOutput.connect(on_output)
        proc.finished.connect(lambda code, _status: self._on_finished(code))
        proc.errorOccurred.connect(lambda _err: self._append(f"falha ao iniciar: {cmd[0]}"))
        self._proc = proc
        proc.start(cmd[0], cmd[1:])

    def _on_finished(self, code: int) -> None:
        if code == 0:
            self._next_in_queue()
            return
        if code in (126, 127):
            self._append("Autorização negada ou cancelada.")
        else:
            self._append(f"o comando terminou com código {code}")
        self.message.emit("Falhou: " + failure_summary(getattr(self, "_proc_output", []), code), True)
        self._queue.clear()
        after, self._after_queue = self._after_queue, None
        self._proc = None
        if after:
            after(False)
        self.refresh()

    # ------------------------------------------------------------------ slots
    @Slot()
    def refresh(self) -> None:
        self._set_busy(True)

        def work():
            try:
                status = system.collect_status(check_repo=True)
            except Exception as exc:  # pragma: no cover - não derrubar a GUI
                status = {**self._status, "error": str(exc)}
            self._statusReady.emit(status)

        threading.Thread(target=work, daemon=True).start()

    @Slot("QVariantList")
    def installPackages(self, names) -> None:
        names = [str(n) for n in names if str(n) in system.ALLOWED_PACKAGES]
        if not names:
            self.message.emit("Nada selecionado para instalar.", True)
            return
        try:
            cmd = system.root_install_command(names)
        except ValueError as exc:
            self.message.emit(str(exc), True)
            return
        self._append("Instalando: " + ", ".join(names) + " (vai pedir sua senha)")
        self._run_queue([cmd], after=lambda ok: ok and self.message.emit("Pacotes instalados.", False))

    @Slot(str)
    def setBootMode(self, mode: str) -> None:
        dm = self._status.get("dm") or system.display_manager()
        root_cmds, result = system.plan_boot_mode(mode, dm)
        if not result.ok:
            self._report_result(result, "")
            return

        def after(ok: bool) -> None:
            if not ok:
                return
            res = system.set_autostart(mode == "desktop+tv", dry_run=self._dry_run)
            self._report_result(res, f"Ao ligar: {system.BOOT_MODES[mode]}")
            self.refresh()

        if root_cmds:
            self._append("Alterando o login automático (vai pedir sua senha)")
            self._run_queue(root_cmds, after=after)
        else:
            after(True)

    @Slot()
    def disableOtherAutologin(self) -> None:
        dm = self._status.get("dm")
        files = [o["file"] for o in self._status.get("autologin_others", [])]
        try:
            cmds = [system.root_disable_other_autologin_command(dm, f) for f in files]
        except ValueError as exc:
            self.message.emit(str(exc), True)
            return
        if not cmds:
            self.message.emit("Nenhum outro login automático encontrado.", False)
            return
        self._append("Desativando o login automático de outros arquivos (vai pedir sua senha)")
        self._run_queue(cmds, after=lambda ok: ok and self.message.emit(
            "Login automático de outros arquivos desativado. Dá para desfazer na página Desfazer.", False))

    @Slot("QVariantList")
    def createLaunchers(self, keys) -> None:
        res = system.create_launchers([str(k) for k in keys], dry_run=self._dry_run)
        self._report_result(res, "Atalhos prontos. Eles aparecem na tela inicial do Bigscreen.")
        self.refresh()

    @Slot()
    def removeLaunchers(self) -> None:
        res = system.remove_launchers(dry_run=self._dry_run)
        self._report_result(res, "Atalhos removidos.")
        self.refresh()

    @Slot(str)
    def switchTo(self, target: str) -> None:
        if self._proc:
            self.message.emit("Espere a tarefa atual terminar.", True)
            return
        self._set_busy(True)
        self._append("Trocando para " + ("o Modo TV…" if target == "tv" else "o Desktop…"))
        dry = self._dry_run

        def work():
            res = system.switch(target, dry_run=dry)
            self._switchDone.emit(res)

        threading.Thread(target=work, daemon=True).start()

    def _after_switch(self, res: system.Result) -> None:
        self._report_result(res, "Pronto.")
        self.refresh()

    @Slot()
    def makeReport(self) -> None:
        self._report = system.diagnostic_report()
        self.reportChanged.emit()
        if self._dry_run:
            self._append("[simulação] relatório gerado só na tela")
            return
        path = system.save_diagnostic(self._report)
        self._append(f"relatório salvo em {path}")
        self.message.emit(f"Relatório salvo em {path}", False)

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.message.emit("Copiado.", False)

    @Slot()
    def undoAll(self) -> None:
        res = system.remove_launchers(dry_run=self._dry_run)
        res2 = system.set_autostart(False, dry_run=self._dry_run)
        res.steps += res2.steps
        res.errors += res2.errors
        res.ok = res.ok and res2.ok
        self._append(res.text())
        dm = self._status.get("dm")
        root_cmds = []
        if dm in system.DM_CONF_DIRS:
            if self._status.get("autologin_ours"):
                root_cmds.append(system.root_autologin_command(dm, None))
            for path in self._status.get("autologin_disabled", []):
                root_cmds.append(system.root_restore_other_autologin_command(dm, path))
        if root_cmds:
            self._run_queue(root_cmds, after=lambda ok: ok and self.message.emit("Tudo desfeito.", False))
        else:
            self.message.emit("Tudo desfeito." if res.ok else "Desfeito com avisos; veja o registro.", not res.ok)
            self.refresh()
