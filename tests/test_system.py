"""Testes do módulo system (sem Qt, sem tocar no sistema real)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modotv import system  # noqa: E402

HELPER = ROOT / "helper" / "modotv-root-helper"


@pytest.fixture(autouse=True)
def isolated_system_paths(tmp_path, monkeypatch):
    """Nenhum teste lê /etc, /usr/share ou /proc da máquina que roda os testes."""
    fake = tmp_path / "sistema"
    for name, sub in [("WAYLAND_SESSIONS", "wayland-sessions"), ("PLASMA_SHELLS", "shells"),
                      ("DISPLAY_MANAGER_LINK", "display-manager.service"),
                      ("INPUT_DEVICES", "input-devices")]:
        monkeypatch.setattr(system, name, str(fake / sub))
    for dm in list(system.DM_CONF_DIRS):
        monkeypatch.setitem(system.DM_CONF_DIRS, dm, str(fake / f"{dm}.conf.d"))
        monkeypatch.setitem(system.DM_MAIN_CONFS, dm, str(fake / f"{dm}.conf"))
    return fake


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("MODOTV_SELF", "")
    monkeypatch.setattr(system.shutil, "which", lambda name: None)
    monkeypatch.setattr(system, "run", lambda cmd, timeout=8.0: (127, ""))
    return tmp_path


# ------------------------------------------------------------ arquivos .desktop

def test_exec_quote_simple_and_spaces():
    assert system.desktop_exec_quote("/usr/bin/steam") == "/usr/bin/steam"
    assert system.desktop_exec_quote("/home/joão/meu app") == '"/home/joão/meu app"'
    assert system.desktop_exec_quote("100%") == '"100%%"'
    assert system.desktop_exec_quote('a"b$c`d') == '"a\\"b\\$c\\`d"'


def test_desktop_exec_doubles_backslashes():
    assert system.desktop_exec(["a\\b"]) == '"a\\\\\\\\b"'


def test_render_rejects_newlines():
    with pytest.raises(ValueError):
        system.render_desktop_file({"Name": "x\nExec=rm"})


def test_create_and_remove_launchers(home):
    res = system.create_launchers(["steam", "desktop", "tv"])
    assert res.ok, res.text()
    for key in ("steam", "desktop", "tv"):
        path = system.launcher_path(key)
        assert path.exists()
        assert "X-ModoTV=true" in path.read_text()
    assert sorted(system.existing_launchers()) == ["desktop", "steam", "tv"]
    # Segunda vez: idempotente.
    again = system.create_launchers(["steam"])
    assert any("sem mudanças" in s for s in again.steps)
    res = system.remove_launchers()
    assert res.ok
    assert system.existing_launchers() == []


def test_never_overwrites_foreign_file(home):
    path = system.launcher_path("steam")
    path.parent.mkdir(parents=True)
    path.write_text("[Desktop Entry]\nName=Meu\n")
    res = system.create_launchers(["steam"])
    assert not res.ok
    assert path.read_text() == "[Desktop Entry]\nName=Meu\n"
    res = system.remove_launchers()
    assert path.exists()


def test_dry_run_writes_nothing(home):
    res = system.create_launchers(["steam", "tv"], dry_run=True)
    assert res.ok
    assert all("[simulação]" in s for s in res.steps if "criaria" in s)
    assert not system.applications_dir().exists()
    res = system.set_autostart(True, dry_run=True)
    assert not system.autostart_path().exists()


def test_autostart_roundtrip(home):
    assert system.set_autostart(True).ok
    text = system.autostart_path().read_text()
    assert "--trocar tv" in text and "--aguardar 6" in text
    assert system.set_autostart(False).ok
    assert not system.autostart_path().exists()


def test_unknown_launcher(home):
    assert not system.create_launchers(["rm -rf"]).ok


# ---------------------------------------------------------------- login manager

def test_parse_ini_section(tmp_path):
    f = tmp_path / "a.conf"
    f.write_text("[General]\nX=1\n# comentário\n[Autologin]\nUser=ana\nSession = plasma.desktop\n")
    assert system.parse_ini_section(str(f), "Autologin") == {"User": "ana", "Session": "plasma.desktop"}
    assert system.parse_ini_section(str(tmp_path / "nada.conf"), "Autologin") == {}


def test_read_dm_autologin_and_boot_mode(home, tmp_path, monkeypatch):
    conf_dir = tmp_path / "sddm.conf.d"
    conf_dir.mkdir()
    monkeypatch.setitem(system.DM_CONF_DIRS, "sddm", str(conf_dir))
    main_conf = tmp_path / "sddm.conf"
    monkeypatch.setitem(system.DM_MAIN_CONFS, "sddm", str(main_conf))
    (conf_dir / "kde_settings.conf").write_text("[Autologin]\nUser=ana\nSession=plasma\n")
    info = system.read_dm_autologin("sddm")
    assert info["ours"] is None and len(info["others"]) == 1
    assert system.boot_mode("sddm") == "desktop"

    # O arquivo principal também é lido, e vem primeiro na lista.
    main_conf.write_text("[Autologin]\nSession=plasma\n")
    others = system.read_dm_autologin("sddm")["others"]
    assert [o["file"] for o in others] == [str(main_conf), str(conf_dir / "kde_settings.conf")]
    main_conf.unlink()

    (conf_dir / system.DM_CONF_NAME).write_text(
        "# Criado pelo Modo TV\n[Autologin]\nUser=ana\nSession=plasma-bigscreen-wayland.desktop\n")
    assert system.boot_mode("sddm") == "tv-session"

    (conf_dir / system.DM_CONF_NAME).write_text("[Autologin]\nUser=ana\nSession=plasma.desktop\n")
    assert system.boot_mode("sddm") == "desktop"
    system.set_autostart(True)
    assert system.boot_mode("sddm") == "desktop+tv"


def test_plan_boot_mode_unsupported_dm(home):
    cmds, res = system.plan_boot_mode("tv-session", "gdm")
    assert cmds == [] and not res.ok


def test_plan_boot_mode_tv_session(home, monkeypatch):
    monkeypatch.setattr(system, "find_bigscreen_session_file", lambda: "plasma-bigscreen-wayland.desktop")
    monkeypatch.setattr(system, "current_user", lambda: "ana")
    cmds, res = system.plan_boot_mode("tv-session", "plasmalogin")
    assert res.ok
    assert cmds == [["pkexec", system.helper_path(), "autologin-set", "plasmalogin", "ana",
                     "plasma-bigscreen-wayland.desktop"]]


def test_install_command_whitelist():
    assert system.root_install_command(["plasma-bigscreen"])[-2:] == ["install", "plasma-bigscreen"]
    with pytest.raises(ValueError):
        system.root_install_command(["plasma-bigscreen", "--overwrite=*"])


# ----------------------------------------------------------------------- troca

def test_switch_dry_run(monkeypatch):
    monkeypatch.setattr(system, "check_session_ready", lambda: [])
    monkeypatch.setattr(system, "pkg_version", lambda name: "6.8.3-1")
    monkeypatch.setattr(system, "current_shell", lambda: "desktop")
    monkeypatch.setattr(system, "swap_session_command", lambda: "/usr/bin/plasma-bigscreen-swap-session")
    res = system.switch("tv", dry_run=True)
    assert res.ok
    assert res.steps == ["[simulação] /usr/bin/plasma-bigscreen-swap-session"]
    res = system.switch("alternar", dry_run=True)
    assert "plasma-bigscreen-swap-session" in res.steps[0]


def test_switch_fallback_and_desktop(monkeypatch):
    monkeypatch.setattr(system, "swap_session_command", lambda: None)
    monkeypatch.setattr(system, "find_bigscreen_shell_id", lambda: "org.kde.plasma.bigscreen")
    assert system.switch_commands("tv") == [["plasmashell", "--replace", "-p", "org.kde.plasma.bigscreen"]]
    assert system.switch_commands("desktop") == [["plasmashell", "--replace", "-p", "org.kde.plasma.desktop"]]


INPUT_DEVICES_SAMPLE = """I: Bus=0003 Vendor=1209 Product=0003 Version=0001
N: Name="libvirtualhid Mouse (Absolute)"
H: Handlers=event20 mouse3 js0
B: EV=f
B: KEY=1f0000 0 0 0 0
B: ABS=3

I: Bus=0003 Vendor=045e Product=0b12 Version=0517
N: Name="Microsoft Xbox Wireless Controller"
H: Handlers=event21 js1
B: EV=20001b
B: KEY=7cdb000000000000 0 0 0 0
B: ABS=3003f

I: Bus=0003 Vendor=046d Product=c21d Version=4014
N: Name="Logitech Joystick"
H: Handlers=event22 js2
B: KEY=fff00000000 0 0 0 0

I: Bus=0011 Vendor=0001 Product=0001 Version=ab83
N: Name="AT Translated Set 2 keyboard"
H: Handlers=sysrq kbd event3
B: KEY=402000000 3803078f800d001 feffffdfffefffff fffffffffffffffe
"""


def test_parse_gamepads_ignores_virtual_mouse():
    assert system.parse_gamepads(INPUT_DEVICES_SAMPLE) == [
        "Microsoft Xbox Wireless Controller", "Logitech Joystick"]
    assert system.parse_gamepads("") == []
    assert system._key_bits("1 0") == {64}
    assert system._key_bits("1 0", word_bits=32) == {32}


def test_desktop_env_strips_bigscreen():
    base = {
        "HOME": "/home/ana",
        "PLASMA_DEFAULT_SHELL": "org.kde.plasma.bigscreen",
        "PLASMA_PLATFORM": "mediacenter",
        "QT_FILE_SELECTORS": "mediacenter",
        "PLASMA_BIGSCREEN_LAUNCH_REASON": "swap",
        "KWIN_IM_SHOW_ALWAYS": "1",
        "XDG_CONFIG_DIRS": "/home/ana/.config/plasma-bigscreen:/etc/xdg",
    }
    env = system.desktop_env(base)
    assert env == {"HOME": "/home/ana", "XDG_CONFIG_DIRS": "/etc/xdg"}
    assert "XDG_CONFIG_DIRS" not in system.desktop_env({"XDG_CONFIG_DIRS": "/x/plasma-bigscreen/"})
    assert base["PLASMA_PLATFORM"] == "mediacenter"  # não altera o original


def _fake_switch_env(monkeypatch, tmp_path, shells):
    """Prepara switch() sem tocar no sistema; devolve o registro das chamadas."""
    calls = {"run": [], "spawn": []}
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("PLASMA_DEFAULT_SHELL", "org.kde.plasma.bigscreen")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(system, "check_session_ready", lambda: [])
    monkeypatch.setattr(system, "pkg_version", lambda name: "6.8.3-1")
    monkeypatch.setattr(system, "swap_session_command", lambda: "/usr/bin/plasma-bigscreen-swap-session")
    monkeypatch.setattr(system.time, "sleep", lambda s: None)
    monkeypatch.setattr(system, "run", lambda cmd, timeout=8.0: (calls["run"].append(cmd), (0, ""))[1])
    monkeypatch.setattr(system, "spawn_detached", lambda cmd, env=None: calls["spawn"].append((cmd, env)))
    seq = iter(shells)
    last = {"v": shells[-1]}

    def shell():
        last["v"] = next(seq, last["v"])
        return last["v"]
    monkeypatch.setattr(system, "current_shell", shell)
    return calls


def test_switch_to_desktop_stops_inputhandler_and_cleans_env(monkeypatch, tmp_path):
    calls = _fake_switch_env(monkeypatch, tmp_path, ["tv", "desktop"])
    res = system.switch("desktop", wait_confirm=5)
    assert res.ok, res.errors
    assert calls["run"] == [system.INPUTHANDLER_STOP]
    (cmd, env), = calls["spawn"]
    assert cmd == ["plasmashell", "--replace", "-p", "org.kde.plasma.desktop"]
    assert "PLASMA_DEFAULT_SHELL" not in env


def test_switch_to_tv_uses_clean_env(monkeypatch, tmp_path):
    calls = _fake_switch_env(monkeypatch, tmp_path, ["desktop", "tv"])
    res = system.switch("tv", wait_confirm=5)
    assert res.ok, res.errors
    assert calls["run"] == []
    (cmd, env), = calls["spawn"]
    assert cmd == ["/usr/bin/plasma-bigscreen-swap-session"]
    assert "PLASMA_DEFAULT_SHELL" not in env


def test_switch_tv_timeout_restores_desktop(monkeypatch, tmp_path):
    calls = _fake_switch_env(monkeypatch, tmp_path, ["desktop"])
    clock = iter(range(0, 1000))
    monkeypatch.setattr(system.time, "monotonic", lambda: next(clock))
    res = system.switch("tv", wait_confirm=3)
    assert not res.ok
    assert calls["run"] == [system.INPUTHANDLER_STOP]
    assert [c for c, _ in calls["spawn"]] == [
        ["/usr/bin/plasma-bigscreen-swap-session"],
        ["plasmashell", "--replace", "-p", "org.kde.plasma.desktop"],
    ]


def test_switch_dry_run_desktop_mentions_inputhandler(monkeypatch):
    monkeypatch.setattr(system, "check_session_ready", lambda: [])
    monkeypatch.setattr(system, "current_shell", lambda: "tv")
    res = system.switch("desktop", dry_run=True)
    assert res.steps[0] == "[simulação] " + system.shlex.join(system.INPUTHANDLER_STOP)


def test_inputhandler_pattern_is_anchored():
    import re
    pattern = re.compile(system.INPUTHANDLER_PATTERN)
    assert pattern.search("plasma-bigscreen-inputhandler")
    assert pattern.search("/usr/bin/plasma-bigscreen-inputhandler --x")
    assert not pattern.search("zsh -c pkill -f plasma-bigscreen-inputhandler")
    assert not pattern.search("grep plasma-bigscreen-inputhandler")


def test_switch_refuses_outside_wayland(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_TYPE", "tty")
    res = system.switch("tv", dry_run=True)
    assert not res.ok


def test_current_shell_detection(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_DESKTOP", "KDE")
    envs: dict[str, dict] = {}
    monkeypatch.setattr(system, "process_env", lambda pid: envs.get(pid, {}))

    # Troca feita pelo plasma-bigscreen-swap-session: sem -p, só a variável.
    swap_line = "456 /usr/bin/plasmashell --replace"
    envs["456"] = {"PLASMA_DEFAULT_SHELL": "org.kde.plasma.bigscreen"}
    monkeypatch.setattr(system, "plasmashell_cmdlines", lambda: [swap_line])
    assert system.current_shell() == "tv"
    # -p explícito vence a variável herdada.
    monkeypatch.setattr(system, "plasmashell_cmdlines",
                        lambda: ["456 /usr/bin/plasmashell --replace -p org.kde.plasma.desktop"])
    assert system.current_shell() == "desktop"
    envs.clear()

    tv_line = "123 /usr/bin/plasmashell -p org.kde.plasma.bigscreen"
    monkeypatch.setattr(system, "plasmashell_cmdlines", lambda: [tv_line])
    assert system.current_shell() == "tv"
    monkeypatch.setattr(system, "plasmashell_cmdlines", lambda: ["123 /usr/bin/plasmashell --no-respawn"])
    assert system.current_shell() == "desktop"
    monkeypatch.setenv("XDG_SESSION_DESKTOP", "plasma-bigscreen-wayland")
    assert system.current_shell() == "tv"
    monkeypatch.setattr(system, "plasmashell_cmdlines", lambda: [])
    assert system.current_shell() == "nenhum"


# --------------------------------------------------------------- helper root

def _helper(*args):
    return subprocess.run(["bash", str(HELPER), *args], capture_output=True, text=True)


@pytest.mark.parametrize("args", [
    ["install", "bash"],
    ["install", "plasma-bigscreen", "--overwrite=/*"],
    ["autologin-set", "gdm", "ana", "plasma.desktop"],
    ["autologin-set", "sddm", "Ana;rm", "plasma.desktop"],
    ["autologin-set", "sddm", "root", "../../etc/passwd"],
    ["autologin-clear", "lightdm"],
    ["qualquer-coisa"],
])
def test_helper_rejects_bad_input(args):
    proc = _helper(*args)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "modotv-root-helper:" in proc.stderr


@pytest.mark.parametrize("args", [
    ["sddm", "/etc/passwd"],
    ["sddm", "/etc/sddm.conf.d/../../etc/shadow"],
    ["sddm", "/etc/sddm.conf.d/zz-modo-tv.conf"],
    ["sddm", "/etc/sddm.conf.d/sub/x.conf"],
    ["sddm", "/etc/plasmalogin.conf"],
    ["gdm", "/etc/gdm/custom.conf"],
])
def test_helper_rejects_bad_other_conf(args):
    script = f'source "{HELPER}"; check_other_conf "$1" "$2"'
    proc = subprocess.run(["bash", "-c", script, "x", *args], capture_output=True, text=True)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "modotv-root-helper:" in proc.stderr


def test_helper_comment_and_restore_autologin(tmp_path):
    original = "[General]\nNumlock=on\n\n[Autologin]\nSession=plasma\nUser=ana\n\n[Theme]\nCurrent=breeze\n"
    conf = tmp_path / "sddm.conf"
    conf.write_text(original)

    def run_fn(fn):
        script = f'source "{HELPER}"; {fn} < "$1"'
        proc = subprocess.run(["bash", "-c", script, "x", str(conf)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        return proc.stdout

    commented = run_fn("comment_autologin")
    assert commented == ("[General]\nNumlock=on\n\n#modo-tv# [Autologin]\n#modo-tv# Session=plasma\n"
                         "#modo-tv# User=ana\n\n[Theme]\nCurrent=breeze\n")
    conf.write_text(commented)
    assert system.parse_ini_section(str(conf), "Autologin") == {}
    assert system._has_disabled_autologin(str(conf))
    assert run_fn("uncomment_autologin") == original


def test_other_autologin_commands(monkeypatch, isolated_system_paths):
    main = system.DM_MAIN_CONFS["sddm"]
    conf_d = system.DM_CONF_DIRS["sddm"]
    cmd = system.root_disable_other_autologin_command("sddm", main)
    assert cmd[0] == "pkexec" and cmd[2:] == ["autologin-disable-other", "sddm", main]
    assert system.root_restore_other_autologin_command("sddm", f"{conf_d}/kde_settings.conf")[2] == \
        "autologin-restore-other"
    for bad in ["/etc/passwd", f"{conf_d}/{system.DM_CONF_NAME}", f"{conf_d}/../x.conf"]:
        with pytest.raises(ValueError):
            system.root_disable_other_autologin_command("sddm", bad)
    with pytest.raises(ValueError):
        system.root_disable_other_autologin_command("gdm", main)


def test_read_dm_autologin_lists_disabled(isolated_system_paths):
    main = Path(system.DM_MAIN_CONFS["sddm"])
    main.parent.mkdir(parents=True, exist_ok=True)
    main.write_text("#modo-tv# [Autologin]\n#modo-tv# Session=plasma\n")
    info = system.read_dm_autologin("sddm")
    assert info["others"] == [] and info["disabled"] == [str(main)]


def test_helper_rejects_root_autologin():
    if os.geteuid() != 0:
        pytest.skip("só verificável rodando como root")
    proc = _helper("autologin-set", "sddm", "root", "plasma.desktop")
    assert proc.returncode == 2


def test_failure_summary_hints():
    pytest.importorskip("PySide6")
    from modotv.backend import failure_summary

    out = ["error: failed retrieving file 'x.pkg.tar.zst' from mirror : The requested URL returned error: 404"]
    assert "pacman -Syu" in failure_summary(out, 1)
    assert "outro programa" in failure_summary(["error: failed to init transaction (unable to lock database)"], 1)
    assert failure_summary([], 126) == "autorização negada ou cancelada"
