# SPDX-License-Identifier: GPL-3.0-or-later
"""Detecção do ambiente e ações do Modo TV.

Este módulo não depende de Qt, para poder ser usado pela linha de comando
(lançadores, autostart) e testado sem interface gráfica.

Regras de segurança:
- nada aqui roda como root; ações administrativas passam pelo helper
  (helper/modotv-root-helper) via pkexec, que valida tudo de novo;
- só tocamos em arquivos criados pelo próprio projeto (marcados com
  X-ModoTV=true ou com o nome zz-modo-tv.conf);
- modo simulação (dry_run) devolve os passos sem executá-los.
"""

from __future__ import annotations

import datetime as _dt
import fcntl
import glob
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

APP_ID = "modo-tv"
MARKER_KEY = "X-ModoTV"
DM_CONF_NAME = "zz-modo-tv.conf"
DM_CONF_DIRS = {
    "sddm": "/etc/sddm.conf.d",
    "plasmalogin": "/etc/plasmalogin.conf.d",
}
# Arquivo principal de cada gerenciador; é lido por último e tem prioridade.
DM_MAIN_CONFS = {
    "sddm": "/etc/sddm.conf",
    "plasmalogin": "/etc/plasmalogin.conf",
}
WAYLAND_SESSIONS = "/usr/share/wayland-sessions"
PLASMA_SHELLS = "/usr/share/plasma/shells"
DISPLAY_MANAGER_LINK = "/etc/systemd/system/display-manager.service"
DESKTOP_SHELL_ID = "org.kde.plasma.desktop"

# Pacotes que a interface oferece. O helper root aceita SOMENTE estes nomes.
PACKAGES = [
    {
        "name": "plasma-bigscreen",
        "label": "Plasma Bigscreen",
        "required": True,
        "description": "A interface de TV do KDE, com suporte a controle.",
    },
    {
        "name": "kdeconnect",
        "label": "KDE Connect",
        "required": False,
        "description": "Use o celular como controle remoto, mouse e teclado.",
    },
    {
        "name": "steam",
        "label": "Steam",
        "required": False,
        "description": "Para abrir o Big Picture a partir do modo TV.",
    },
    {
        "name": "plasma-keyboard",
        "label": "Teclado virtual do Plasma",
        "required": False,
        "description": "Digitar na tela usando o controle.",
    },
    {
        "name": "libcec",
        "label": "libcec (HDMI-CEC)",
        "required": False,
        "description": "Controle remoto da TV via HDMI (precisa de adaptador na maioria dos PCs).",
    },
]
ALLOWED_PACKAGES = {p["name"] for p in PACKAGES}

BOOT_MODES = {
    "desktop": "Desktop normal",
    "tv-session": "Direto na TV (sessão Bigscreen)",
    "desktop+tv": "Desktop + TV automática",
}


# ---------------------------------------------------------------------------
# Caminhos XDG
# ---------------------------------------------------------------------------

def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var, "")
    return Path(value) if value.startswith("/") else Path.home() / default


def state_dir() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state") / APP_ID


def applications_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / "applications"


def autostart_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "autostart"


def runtime_dir() -> Path | None:
    value = os.environ.get("XDG_RUNTIME_DIR", "")
    return Path(value) if value.startswith("/") and os.path.isdir(value) else None


# ---------------------------------------------------------------------------
# Execução de comandos
# ---------------------------------------------------------------------------

def run(cmd: list[str], timeout: float = 8.0) -> tuple[int, str]:
    """Roda um comando e devolve (código, saída). Nunca levanta exceção."""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            env={**os.environ, "LC_ALL": "C"},
        )
        return proc.returncode, proc.stdout.strip()
    except FileNotFoundError:
        return 127, f"comando não encontrado: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"tempo esgotado: {' '.join(cmd)}"
    except OSError as exc:  # pragma: no cover - defensivo
        return 126, str(exc)


def spawn_detached(cmd: list[str], env: dict[str, str] | None = None) -> None:
    """Inicia um processo que sobrevive ao fim deste programa.

    Preferimos systemd-run --user --scope, que coloca o processo numa unidade
    própria (não morre junto com a janela/terminal que o iniciou). Tem que ser
    um scope, não um serviço: o plasma-bigscreen-swap-session abre o
    plasmashell em segundo plano e sai, e num serviço o systemd mataria esse
    plasmashell junto com o script.
    """
    if shutil.which("systemd-run") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        unit = f"modo-tv-{int(time.time())}"
        full = ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *cmd]
    else:
        full = cmd
    subprocess.Popen(  # noqa: S603 - lista fixa, sem shell
        full,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=env,
    )


# ---------------------------------------------------------------------------
# Detecção
# ---------------------------------------------------------------------------

def pkg_version(name: str) -> str | None:
    code, out = run(["pacman", "-Q", name])
    if code == 0 and out:
        parts = out.split()
        return parts[1] if len(parts) > 1 else out
    return None


def pkg_available(name: str) -> bool:
    code, _ = run(["pacman", "-Si", name], timeout=15)
    return code == 0


def plasma_version() -> str | None:
    code, out = run(["plasmashell", "--version"])
    if code == 0 and out:
        match = re.search(r"(\d+\.\d+(?:\.\d+)?)", out)
        return match.group(1) if match else out
    return None


def find_bigscreen_session_file() -> str | None:
    """Nome do .desktop da sessão Bigscreen (ex.: plasma-bigscreen-wayland.desktop)."""
    hits = sorted(glob.glob(os.path.join(WAYLAND_SESSIONS, "*bigscreen*.desktop")))
    return os.path.basename(hits[0]) if hits else None


def find_desktop_session_file() -> str | None:
    for name in ("plasma.desktop", "plasmawayland.desktop"):
        if os.path.exists(os.path.join(WAYLAND_SESSIONS, name)):
            return name
    return None


def find_bigscreen_shell_id() -> str:
    hits = sorted(glob.glob(os.path.join(PLASMA_SHELLS, "*bigscreen*")))
    return os.path.basename(hits[0]) if hits else "org.kde.plasma.bigscreen"


def swap_session_command() -> str | None:
    return shutil.which("plasma-bigscreen-swap-session")


def display_manager() -> str | None:
    """Nome do gerenciador de login ativo (sddm, plasmalogin, ...)."""
    try:
        target = os.path.basename(os.readlink(DISPLAY_MANAGER_LINK))
    except OSError:
        return None
    return target.removesuffix(".service") or None


def session_info() -> dict:
    return {
        "type": os.environ.get("XDG_SESSION_TYPE", ""),
        "desktop": os.environ.get("XDG_SESSION_DESKTOP", "") or os.environ.get("DESKTOP_SESSION", ""),
        "runtime_dir": bool(runtime_dir()),
        "dbus": bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")),
    }


def plasmashell_cmdlines() -> list[str]:
    code, out = run(["pgrep", "-a", "plasmashell"])
    return out.splitlines() if code == 0 else []


def process_env(pid: str) -> dict[str, str]:
    """Ambiente de um processo do próprio usuário ({} se não der para ler)."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return {}
    env = {}
    for item in raw.split(b"\0"):
        key, sep, value = item.partition(b"=")
        if sep:
            env[key.decode(errors="replace")] = value.decode(errors="replace")
    return env


def shell_plugin(line: str) -> str:
    """Shell de uma linha do 'pgrep -a plasmashell' ('' se for o padrão).

    O -p explícito vale primeiro. Sem ele, o plasmashell usa a variável
    PLASMA_DEFAULT_SHELL, que é como o plasma-bigscreen-swap-session abre a TV.
    """
    parts = line.split()
    for i, arg in enumerate(parts):
        if arg in ("-p", "--shell-plugin") and i + 1 < len(parts):
            return parts[i + 1]
        if arg.startswith("--shell-plugin="):
            return arg.split("=", 1)[1]
    if parts and parts[0].isdigit():
        return process_env(parts[0]).get("PLASMA_DEFAULT_SHELL", "")
    return ""


def current_shell() -> str:
    """'tv', 'desktop' ou 'nenhum'.

    A prova é o processo plasmashell em execução (com -p ...bigscreen ou
    PLASMA_DEFAULT_SHELL de Bigscreen) ou a sessão nativa do Bigscreen.
    Arquivos de estado não são usados como prova.
    """
    lines = plasmashell_cmdlines()
    if not lines:
        return "nenhum"
    plugins = [shell_plugin(line) for line in lines]
    if any("bigscreen" in p for p in plugins):
        return "tv"
    if any(p == DESKTOP_SHELL_ID for p in plugins):
        return "desktop"
    if "bigscreen" in session_info()["desktop"].lower():
        # Sessão nativa sem shell explícito: o padrão é o Bigscreen.
        return "tv"
    return "desktop"


def inputhandler_running() -> bool:
    code, _ = run(["pgrep", "-f", INPUTHANDLER_PATTERN])
    return code == 0


INPUT_DEVICES = "/proc/bus/input/devices"
# Faixas de botões do kernel: BTN_JOYSTICK (0x120–0x12f) e BTN_GAMEPAD (0x130–0x13f).
_GAMEPAD_BUTTONS = range(0x120, 0x140)


def _key_bits(bitmap: str, word_bits: int = 64) -> set[int]:
    """Converte a linha 'B: KEY=...' (palavras hex, a mais alta primeiro) em bits."""
    bits = set()
    for i, word in enumerate(reversed(bitmap.split())):
        try:
            value = int(word, 16)
        except ValueError:
            return set()
        for b in range(word_bits):
            if value >> b & 1:
                bits.add(i * word_bits + b)
    return bits


def parse_gamepads(text: str, word_bits: int = 64) -> list[str]:
    """Nomes dos controles em /proc/bus/input/devices.

    Conta só dispositivos com botões de joystick/gamepad. Mouses absolutos
    virtuais (Sunshine, tablets) também ganham um js*, mas só têm botões de
    mouse, e não são controles.
    """
    names = []
    for block in text.split("\n\n"):
        if not re.search(r"^H: Handlers=.*\bjs\d+", block, re.M):
            continue
        keys = re.search(r"^B: KEY=(.*)$", block, re.M)
        if not keys or not _key_bits(keys.group(1), word_bits) & set(_GAMEPAD_BUTTONS):
            continue
        match = re.search(r'^N: Name="([^"]*)"', block, re.M)
        if match and match.group(1) not in names:
            names.append(match.group(1))
    return names


def controllers() -> list[str]:
    try:
        text = Path(INPUT_DEVICES).read_text(errors="replace")
    except OSError:
        return []
    return parse_gamepads(text, 64 if sys.maxsize > 2**32 else 32)


# Prefixo que o helper põe nas linhas de [Autologin] que ele desativou.
DISABLED_MARK = "#modo-tv# "


def read_dm_autologin(dm: str | None) -> dict:
    """Lê o arquivo do projeto e procura outras configurações de autologin.

    "disabled" lista os arquivos em que o Modo TV comentou a seção.
    """
    result = {"ours": None, "others": [], "disabled": []}
    if not dm or dm not in DM_CONF_DIRS:
        return result
    conf_dir = DM_CONF_DIRS[dm]
    ours = os.path.join(conf_dir, DM_CONF_NAME)
    candidates = sorted(glob.glob(os.path.join(conf_dir, "*.conf")))
    main_conf = DM_MAIN_CONFS.get(dm, "")
    if main_conf and os.path.exists(main_conf):
        candidates.insert(0, main_conf)
    for path in candidates:
        if path != ours and _has_disabled_autologin(path):
            result["disabled"].append(path)
        section = parse_ini_section(path, "Autologin")
        if not section:
            continue
        entry = {"file": path, "session": section.get("Session", ""), "user": section.get("User", "")}
        if path == ours:
            result["ours"] = entry
        else:
            result["others"].append(entry)
    return result


def _has_disabled_autologin(path: str) -> bool:
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return False
    return any(line.startswith(DISABLED_MARK) for line in text.splitlines())


def parse_ini_section(path: str, wanted: str) -> dict:
    """Parser mínimo de INI: nunca executa nada, só lê chave=valor."""
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return {}
    data: dict[str, str] = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            continue
        if current == wanted and "=" in line:
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip()
    return data


def autostart_path() -> Path:
    return autostart_dir() / f"{APP_ID}-autostart.desktop"


def boot_mode(dm: str | None = None) -> str:
    dm = dm if dm is not None else display_manager()
    ours = read_dm_autologin(dm)["ours"]
    has_autostart = is_ours(autostart_path())
    if ours and "bigscreen" in ours["session"]:
        return "tv-session"
    if ours and has_autostart:
        return "desktop+tv"
    return "desktop"


# ---------------------------------------------------------------------------
# Arquivos .desktop (lançadores e autostart)
# ---------------------------------------------------------------------------

def desktop_exec_quote(arg: str) -> str:
    """Escapa um argumento para o campo Exec da especificação .desktop."""
    if arg and re.fullmatch(r"[A-Za-z0-9_@+=:,./-]+", arg):
        return arg
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    escaped = escaped.replace("%", "%%")
    return f'"{escaped}"'


def desktop_exec(args: list[str]) -> str:
    # Dentro de arquivos .desktop a barra invertida também é escape de string,
    # por isso ela é dobrada mais uma vez.
    return " ".join(desktop_exec_quote(a) for a in args).replace("\\", "\\\\")


def self_command() -> list[str]:
    """Como este programa deve ser chamado pelos lançadores."""
    wrapper = os.environ.get("MODOTV_SELF")
    if wrapper and os.path.isabs(wrapper) and os.access(wrapper, os.X_OK):
        return [wrapper]
    found = shutil.which("modo-tv")
    if found:
        return [os.path.abspath(found)]
    return [sys.executable, "-P", str(Path(__file__).resolve().parent.parent / "run.py")]


def launcher_specs() -> dict[str, dict]:
    me = self_command()
    return {
        "steam": {
            "Name": "Steam (Big Picture)",
            "Comment": "Abre a Steam no modo de TV",
            "Exec": desktop_exec(["steam", "-gamepadui"]),
            "Icon": "steam",
        },
        "desktop": {
            "Name": "Voltar ao Desktop",
            "Comment": "Sai do modo TV e volta ao Plasma Desktop",
            "Exec": desktop_exec([*me, "--trocar", "desktop"]),
            "Icon": "user-desktop",
        },
        "tv": {
            "Name": "Entrar no Modo TV",
            "Comment": "Troca para o Plasma Bigscreen na mesma sessão",
            "Exec": desktop_exec([*me, "--trocar", "tv"]),
            "Icon": "video-television",
        },
    }


def launcher_path(key: str) -> Path:
    return applications_dir() / f"{APP_ID}-{key}.desktop"


def is_ours(path: Path) -> bool:
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return False
    return f"{MARKER_KEY}=true" in text


def render_desktop_file(fields: dict[str, str], extra: dict[str, str] | None = None) -> str:
    lines = ["[Desktop Entry]", "Type=Application"]
    for key, value in {**fields, **(extra or {})}.items():
        if "\n" in value:
            raise ValueError(f"quebra de linha não permitida em {key}")
        lines.append(f"{key}={value}")
    lines.append(f"{MARKER_KEY}=true")
    return "\n".join(lines) + "\n"


@dataclass
class Result:
    ok: bool = True
    steps: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add(self, text: str) -> None:
        self.steps.append(text)

    def fail(self, text: str) -> None:
        self.ok = False
        self.errors.append(text)

    def text(self) -> str:
        out = list(self.steps)
        out += [f"ERRO: {e}" for e in self.errors]
        return "\n".join(out)


def write_owned_file(path: Path, content: str, dry_run: bool, result: Result) -> None:
    """Escreve só se o arquivo não existir ou já for do projeto."""
    if path.exists() and not is_ours(path):
        result.fail(f"{path} já existe e não foi criado pelo Modo TV; não vou sobrescrever.")
        return
    if path.exists() and path.read_text(errors="replace") == content:
        result.add(f"sem mudanças: {path}")
        return
    if dry_run:
        result.add(f"[simulação] criaria {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    os.chmod(tmp, 0o644)
    tmp.replace(path)
    result.add(f"criado: {path}")
    log_event(f"criado {path}")


def remove_owned_file(path: Path, dry_run: bool, result: Result) -> None:
    if not path.exists():
        return
    if not is_ours(path):
        result.fail(f"{path} não é do Modo TV; deixei como está.")
        return
    if dry_run:
        result.add(f"[simulação] removeria {path}")
        return
    path.unlink()
    result.add(f"removido: {path}")
    log_event(f"removido {path}")


def create_launchers(keys: list[str], dry_run: bool = False) -> Result:
    result = Result()
    specs = launcher_specs()
    for key in keys:
        if key not in specs:
            result.fail(f"atalho desconhecido: {key}")
            continue
        if key == "steam" and not shutil.which("steam"):
            result.add("aviso: Steam não encontrada; o atalho só vai funcionar depois de instalar.")
        content = render_desktop_file(specs[key], {"Categories": "Game;" if key == "steam" else "System;"})
        write_owned_file(launcher_path(key), content, dry_run, result)
    if not dry_run and shutil.which("kbuildsycoca6"):
        run(["kbuildsycoca6"], timeout=30)
    return result


def remove_launchers(dry_run: bool = False) -> Result:
    result = Result()
    for key in launcher_specs():
        remove_owned_file(launcher_path(key), dry_run, result)
    if not result.steps and not result.errors:
        result.add("nenhum atalho do Modo TV para remover")
    return result


def existing_launchers() -> list[str]:
    return [k for k in launcher_specs() if is_ours(launcher_path(k))]


def set_autostart(enabled: bool, dry_run: bool = False) -> Result:
    result = Result()
    path = autostart_path()
    if not enabled:
        remove_owned_file(path, dry_run, result)
        return result
    fields = {
        "Name": "Modo TV (autostart)",
        "Exec": desktop_exec([*self_command(), "--trocar", "tv", "--aguardar", "6"]),
        "X-KDE-autostart-phase": "2",
        "NoDisplay": "true",
    }
    write_owned_file(path, render_desktop_file(fields), dry_run, result)
    return result


# ---------------------------------------------------------------------------
# Ações administrativas (via pkexec + helper)
# ---------------------------------------------------------------------------

def helper_path() -> str:
    return str(Path(__file__).resolve().parent.parent / "helper" / "modotv-root-helper")


def root_install_command(packages: list[str]) -> list[str]:
    bad = [p for p in packages if p not in ALLOWED_PACKAGES]
    if bad:
        raise ValueError(f"pacotes não permitidos: {', '.join(bad)}")
    return ["pkexec", helper_path(), "install", *packages]


def root_autologin_command(dm: str, session_file: str | None) -> list[str]:
    if dm not in DM_CONF_DIRS:
        raise ValueError(f"gerenciador de login não suportado: {dm}")
    if session_file is None:
        return ["pkexec", helper_path(), "autologin-clear", dm]
    user = current_user()
    return ["pkexec", helper_path(), "autologin-set", dm, user, session_file]


def _check_other_dm_conf(dm: str, path: str) -> None:
    """Mesma regra do helper: arquivo principal ou um .conf da pasta, nunca o nosso."""
    if dm not in DM_CONF_DIRS:
        raise ValueError(f"gerenciador de login não suportado: {dm}")
    if path == DM_MAIN_CONFS.get(dm):
        return
    if (os.path.dirname(path) != DM_CONF_DIRS[dm]
            or not re.fullmatch(r"[A-Za-z0-9._-]+\.conf", os.path.basename(path))
            or os.path.basename(path) == DM_CONF_NAME):
        raise ValueError(f"arquivo não permitido: {path}")


def root_disable_other_autologin_command(dm: str, path: str) -> list[str]:
    _check_other_dm_conf(dm, path)
    return ["pkexec", helper_path(), "autologin-disable-other", dm, path]


def root_restore_other_autologin_command(dm: str, path: str) -> list[str]:
    _check_other_dm_conf(dm, path)
    return ["pkexec", helper_path(), "autologin-restore-other", dm, path]


def current_user() -> str:
    import pwd

    return pwd.getpwuid(os.getuid()).pw_name


def plan_boot_mode(mode: str, dm: str | None) -> tuple[list[list[str]], Result]:
    """Devolve (comandos root a rodar, resultado das partes sem root)."""
    result = Result()
    root_cmds: list[list[str]] = []
    if mode not in BOOT_MODES:
        result.fail(f"modo desconhecido: {mode}")
        return root_cmds, result
    if mode != "desktop" and dm not in DM_CONF_DIRS:
        result.fail(
            f"gerenciador de login '{dm or 'nenhum'}' não é suportado; "
            "suportados: SDDM e Plasma Login Manager."
        )
        return root_cmds, result
    if mode == "tv-session":
        session = find_bigscreen_session_file()
        if not session:
            result.fail("sessão do Bigscreen não encontrada; instale o plasma-bigscreen primeiro.")
            return root_cmds, result
        root_cmds.append(root_autologin_command(dm, session))
    elif mode == "desktop+tv":
        session = find_desktop_session_file()
        if not session:
            result.fail("sessão Plasma (Wayland) não encontrada.")
            return root_cmds, result
        root_cmds.append(root_autologin_command(dm, session))
    elif dm in DM_CONF_DIRS and read_dm_autologin(dm)["ours"]:
        root_cmds.append(root_autologin_command(dm, None))
    return root_cmds, result


# ---------------------------------------------------------------------------
# Troca de interface
# ---------------------------------------------------------------------------

class SwitchLocked(RuntimeError):
    pass


def _lock():
    base = runtime_dir() or Path("/tmp")
    handle = open(base / f"{APP_ID}.lock", "w")  # noqa: SIM115 - mantido aberto até o fim
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        handle.close()
        raise SwitchLocked("já existe uma troca em andamento") from exc
    return handle


def switch_commands(target: str) -> list[list[str]]:
    if target == "tv":
        swap = swap_session_command()
        if swap:
            return [[swap]]
        return [["plasmashell", "--replace", "-p", find_bigscreen_shell_id()]]
    if target == "desktop":
        return [["plasmashell", "--replace", "-p", DESKTOP_SHELL_ID]]
    raise ValueError(f"destino inválido: {target}")


# Variáveis que o plasma-bigscreen-common-env define para o shell de TV.
BIGSCREEN_ENV_VARS = (
    "PLASMA_DEFAULT_SHELL",
    "PLASMA_PLATFORM",
    "QT_FILE_SELECTORS",
    "PLASMA_BIGSCREEN_LAUNCH_REASON",
    "KWIN_IM_SHOW_ALWAYS",
    "QT_ENABLE_GLYPH_CACHE_WORKAROUND",
)


def desktop_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Ambiente sem as variáveis do Bigscreen.

    Quem roda dentro do modo TV herda essas variáveis; sem limpá-las, o
    plasmashell do Desktop abriria com configurações de TV e o
    swap-session acharia que já está no Bigscreen.
    """
    env = dict(os.environ if base is None else base)
    for key in BIGSCREEN_ENV_VARS:
        env.pop(key, None)
    dirs = [d for d in env.get("XDG_CONFIG_DIRS", "").split(":")
            if d and os.path.basename(d.rstrip("/")) != "plasma-bigscreen"]
    if dirs:
        env["XDG_CONFIG_DIRS"] = ":".join(dirs)
    else:
        env.pop("XDG_CONFIG_DIRS", None)
    return env


# Ancorado no início da linha de comando: sem o ^, o -f também pegaria
# qualquer shell, editor ou grep que tivesse esse nome nos argumentos.
INPUTHANDLER_PATTERN = r"^(/usr/bin/)?plasma-bigscreen-inputhandler( |$)"
INPUTHANDLER_STOP = ["pkill", "-f", INPUTHANDLER_PATTERN]


def stop_inputhandler() -> None:
    """Encerra o tradutor de controle do Bigscreen (não é usado no Desktop)."""
    run(INPUTHANDLER_STOP)


def check_session_ready() -> list[str]:
    problems = []
    info = session_info()
    if info["type"] != "wayland":
        problems.append(f"sessão não é Wayland (XDG_SESSION_TYPE={info['type'] or 'vazio'})")
    if not info["runtime_dir"]:
        problems.append("XDG_RUNTIME_DIR ausente")
    if not info["dbus"]:
        problems.append("sem acesso ao D-Bus da sessão")
    return problems


# Na primeira troca o plasma-bigscreen-envmanager aplica as configurações
# antes de abrir o shell, o que passou de 12 s num notebook real.
SWITCH_TIMEOUT = 30.0


def switch(target: str, dry_run: bool = False, wait_confirm: float = SWITCH_TIMEOUT) -> Result:
    result = Result()
    if target == "alternar":
        target = "desktop" if current_shell() == "tv" else "tv"
    problems = check_session_ready()
    if problems:
        for p in problems:
            result.fail(p)
        return result
    if target == "tv" and pkg_version("plasma-bigscreen") is None:
        result.fail("plasma-bigscreen não está instalado")
        return result
    if current_shell() == target:
        result.add(f"já está em: {'Modo TV' if target == 'tv' else 'Desktop'}")
        if target == "desktop" and not dry_run and inputhandler_running():
            # Sobra de uma troca antiga: o tradutor de controle ficou rodando.
            stop_inputhandler()
            result.add("tradutor de controle do Bigscreen encerrado")
        return result

    cmds = switch_commands(target)
    if dry_run:
        if target == "desktop":
            result.add("[simulação] " + shlex.join(INPUTHANDLER_STOP))
        for cmd in cmds:
            result.add("[simulação] " + shlex.join(cmd))
        return result
    env = desktop_env()

    try:
        lock = _lock()
    except SwitchLocked as exc:
        result.fail(str(exc))
        return result
    try:
        if target == "desktop":
            result.add("executando: " + shlex.join(INPUTHANDLER_STOP))
            stop_inputhandler()
        for cmd in cmds:
            result.add("executando: " + shlex.join(cmd))
            spawn_detached(cmd, env=env)
        deadline = time.monotonic() + wait_confirm
        while time.monotonic() < deadline:
            time.sleep(0.5)
            if current_shell() == target:
                result.add("troca confirmada")
                log_event(f"troca para {target} confirmada")
                return result
        result.fail("a troca não foi confirmada a tempo")
        log_event(f"troca para {target} NÃO confirmada")
        if target == "tv":
            result.add("tentando restaurar o Desktop…")
            stop_inputhandler()
            spawn_detached(switch_commands("desktop")[0], env=env)
    finally:
        lock.close()
    return result


# ---------------------------------------------------------------------------
# Registro e diagnóstico
# ---------------------------------------------------------------------------

def log_event(text: str) -> None:
    try:
        logs = state_dir() / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().isoformat(timespec="seconds")
        with open(logs / "modo-tv.log", "a") as fh:
            fh.write(f"{stamp} {text}\n")
    except OSError:
        pass


def collect_status(check_repo: bool = False) -> dict:
    dm = display_manager()
    autologin = read_dm_autologin(dm)
    packages = []
    for spec in PACKAGES:
        version = pkg_version(spec["name"])
        entry = {**spec, "version": version or "", "installed": version is not None}
        if check_repo and version is None:
            entry["available"] = pkg_available(spec["name"])
        else:
            entry["available"] = True
        packages.append(entry)
    return {
        "plasma": plasma_version() or "",
        "session": session_info(),
        "shell": current_shell(),
        "dm": dm or "",
        "dm_supported": dm in DM_CONF_DIRS,
        "boot_mode": boot_mode(dm),
        "autologin_ours": autologin["ours"] or {},
        "autologin_others": autologin["others"],
        "autologin_disabled": autologin["disabled"],
        "bigscreen_session": find_bigscreen_session_file() or "",
        "swap_session": swap_session_command() or "",
        "inputhandler": inputhandler_running(),
        "controllers": controllers(),
        "packages": packages,
        "launchers": existing_launchers(),
        "autostart": is_ours(autostart_path()),
    }


def diagnostic_report() -> str:
    st = collect_status(check_repo=False)
    sess = st["session"]

    def yn(v: bool) -> str:
        return "sim" if v else "não"

    lines = [
        "# Diagnóstico do Modo TV",
        "",
        f"Gerado em {_dt.datetime.now().isoformat(timespec='seconds')}. Revise antes de compartilhar.",
        "",
        "## Sistema",
        f"- Plasma: {st['plasma'] or 'não encontrado'}",
        f"- Sessão: {sess['type'] or '?'} ({sess['desktop'] or '?'})",
        f"- XDG_RUNTIME_DIR: {yn(sess['runtime_dir'])} · D-Bus: {yn(sess['dbus'])}",
        f"- Interface atual: {st['shell']}",
        f"- Gerenciador de login: {st['dm'] or 'não detectado'} (suportado: {yn(st['dm_supported'])})",
        f"- Modo ao ligar: {BOOT_MODES.get(st['boot_mode'], st['boot_mode'])}",
        "",
        "## Pacotes",
    ]
    for p in st["packages"]:
        lines.append(f"- {p['name']}: {p['version'] or 'não instalado'}")
    lines += [
        "",
        "## Bigscreen",
        f"- Sessão de login: {st['bigscreen_session'] or 'não encontrada'}",
        f"- plasma-bigscreen-swap-session: {st['swap_session'] or 'não encontrado'}",
        f"- Shell Bigscreen: {find_bigscreen_shell_id()}",
        f"- Tradutor de controle (inputhandler) rodando: {yn(st['inputhandler'])}",
        "- Controles detectados: " + (", ".join(st["controllers"]) or "nenhum"),
        "",
        "## Login automático",
    ]
    if st["autologin_ours"]:
        a = st["autologin_ours"]
        lines.append(f"- Do Modo TV: {a['file']} → {a['session']}")
    for a in st["autologin_others"]:
        lines.append(f"- Outro: {a['file']} → {a['session'] or '(sem sessão)'}")
    for path in st.get("autologin_disabled", []):
        lines.append(f"- Desativado pelo Modo TV: {path}")
    if not st["autologin_ours"] and not st["autologin_others"]:
        lines.append("- nenhum")
    lines += ["", "## Arquivos do Modo TV"]
    for key in st["launchers"]:
        lines.append(f"- {launcher_path(key)}")
    if st["autostart"]:
        lines.append(f"- {autostart_path()}")
    if not st["launchers"] and not st["autostart"]:
        lines.append("- nenhum")

    lines += ["", "## plasmashell", "```"]
    lines += plasmashell_cmdlines() or ["(não está rodando)"]
    _, helptext = run(["plasmashell", "--help"])
    useful = [ln for ln in helptext.splitlines() if re.search(r"--replace|-p,|--shell", ln)]
    lines += useful or ["(--help sem opções -p/--replace reconhecíveis)"]
    _, unit = run(["systemctl", "--user", "is-active", "plasma-plasmashell.service"])
    lines += [f"plasma-plasmashell.service: {unit or '?'}", "```"]

    log = state_dir() / "logs" / "modo-tv.log"
    if log.exists():
        tail = log.read_text(errors="replace").splitlines()[-15:]
        lines += ["", "## Últimos eventos", "```", *tail, "```"]
    return "\n".join(lines) + "\n"


def save_diagnostic(text: str) -> Path:
    out_dir = state_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"diagnostico-{_dt.datetime.now():%Y%m%d-%H%M%S}.md"
    path.write_text(text)
    return path
