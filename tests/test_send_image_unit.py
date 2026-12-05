"""Unit tests for SendImage clipboard path (mocked X / xclip)."""

from __future__ import annotations

import sys
import types
from pathlib import Path


def _install_stubs() -> None:
    """Stub Linux-only deps so agent.chat imports on macOS hosts."""
    if "pyatspi" not in sys.modules:
        sys.modules["pyatspi"] = types.ModuleType("pyatspi")
    if "Xlib" not in sys.modules:
        xlib = types.ModuleType("Xlib")
        xlib.X = types.SimpleNamespace()
        xlib.display = types.ModuleType("Xlib.display")
        xlib.ext = types.ModuleType("Xlib.ext")
        sys.modules["Xlib"] = xlib
        sys.modules["Xlib.display"] = xlib.display
        sys.modules["Xlib.ext"] = xlib.ext
        sys.modules["Xlib.ext.xtest"] = types.ModuleType("Xlib.ext.xtest")
        sys.modules["Xlib.ext.composite"] = types.ModuleType("Xlib.ext.composite")


_install_stubs()

from agent import chat  # noqa: E402


def _fake_proc() -> types.SimpleNamespace:
    """Minimal Popen stand-in for clipboard holder tests."""
    return types.SimpleNamespace(
        poll=lambda: None,
        wait=lambda timeout=None: 0,
        kill=lambda: None,
        stderr=None,
        returncode=0,
        pid=4242,
    )


def test_send_image_returns_false_on_xlib_connect_error(monkeypatch, tmp_path: Path) -> None:
    """X Display connect failures must become (False, detail), not a traceback."""
    monkeypatch.setattr(chat, "_popup_guard", lambda: None)
    monkeypatch.setattr(chat, "current_chat", lambda: "文件传输助手")
    monkeypatch.setattr(
        chat, "_clipboard_hold_image", lambda path, mime: (_fake_proc(), "")
    )
    monkeypatch.setattr(
        chat.geometry, "node_physical_rect", lambda *a, **k: (10, 20, 100, 40)
    )

    def _boom(*_a, **_k):
        raise ConnectionError(
            "File \"/usr/lib/python3/dist-packages/Xlib/support/unix_connect.py\", "
            "line 104, in get_socket"
        )

    monkeypatch.setattr(chat.inputmod, "click_at", _boom)
    import agent.capture as capture_mod

    monkeypatch.setattr(capture_mod, "MEDIA_DIR", tmp_path)

    gif = b"GIF89a" + b"\x00" * 20
    ok, detail = chat.send_image("", gif, mime="image/gif")
    assert ok is False
    assert "发图失败" in detail


def test_clipboard_hold_image_omits_loops_and_sets_display(
    monkeypatch, tmp_path: Path
) -> None:
    """xclip must omit -loops, set DISPLAY, and track the forked holder PID."""
    seen: dict = {}

    class _FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["cmd"] = list(cmd)
            seen["env"] = kwargs.get("env") or {}
            self.stderr = None
            self.returncode = 0
            self.pid = 99

        def poll(self):
            # Parent exits immediately (xclip 0.13 fork).
            return 0

        def wait(self, timeout=None):
            return 0

        def kill(self):
            return None

    import subprocess as sp

    monkeypatch.setattr(sp, "Popen", _FakePopen)
    monkeypatch.setattr(chat, "_find_xclip_by_path", lambda path, exclude_pid=0: 777)
    monkeypatch.setattr(chat, "_clipboard_readback_ok", lambda path, mime: True)
    monkeypatch.setattr(chat._XclipHolder, "poll", lambda self: None)
    monkeypatch.delenv("DISPLAY", raising=False)
    path = tmp_path / "a.gif"
    path.write_bytes(b"GIF89a")
    chat._last_xclip_proc = None
    proc, err = chat._clipboard_hold_image(path, "image/gif")
    assert err == ""
    assert proc is not None
    assert getattr(proc, "pid", None) == 777
    assert seen["env"].get("DISPLAY") == ":77"
    assert "-loops" not in seen["cmd"]
    assert "pkill" not in " ".join(seen["cmd"])


def test_send_image_releases_lock_before_xclip(monkeypatch, tmp_path: Path) -> None:
    """xclip start must not run while UI_LOCK is held."""
    from agent.ui import UI_LOCK

    states: list[bool] = []

    def _hold(path, mime):
        states.append(UI_LOCK.locked())
        return _fake_proc(), ""

    monkeypatch.setattr(chat, "_popup_guard", lambda: None)
    monkeypatch.setattr(chat, "current_chat", lambda: "文件传输助手")
    monkeypatch.setattr(chat, "_clipboard_hold_image", _hold)
    monkeypatch.setattr(chat, "_confirm_image_bubble", lambda *a, **k: True)
    monkeypatch.setattr(
        chat.geometry, "node_physical_rect", lambda *a, **k: (10, 20, 100, 40)
    )
    monkeypatch.setattr(chat.inputmod, "click_at", lambda *a, **k: None)
    monkeypatch.setattr(chat.inputmod, "chord", lambda *a, **k: None)
    monkeypatch.setattr(chat.inputmod, "tap_key", lambda *a, **k: None)
    import agent.capture as capture_mod

    monkeypatch.setattr(capture_mod, "MEDIA_DIR", tmp_path)
    ok, detail = chat.send_image("", b"GIF89a" + b"\x00" * 20, mime="image/gif")
    assert ok is True, detail
    assert states == [False]


def test_send_image_fails_when_bubble_missing(monkeypatch, tmp_path: Path) -> None:
    """Paste keys alone are not success; missing bubble must return 未出现."""
    monkeypatch.setattr(chat, "_popup_guard", lambda: None)
    monkeypatch.setattr(chat, "current_chat", lambda: "文件传输助手")
    monkeypatch.setattr(
        chat, "_clipboard_hold_image", lambda path, mime: (_fake_proc(), "")
    )
    monkeypatch.setattr(chat, "_confirm_image_bubble", lambda *a, **k: False)
    monkeypatch.setattr(
        chat.geometry, "node_physical_rect", lambda *a, **k: (10, 20, 100, 40)
    )
    monkeypatch.setattr(chat.inputmod, "click_at", lambda *a, **k: None)
    monkeypatch.setattr(chat.inputmod, "chord", lambda *a, **k: None)
    monkeypatch.setattr(chat.inputmod, "tap_key", lambda *a, **k: None)
    import agent.capture as capture_mod

    monkeypatch.setattr(capture_mod, "MEDIA_DIR", tmp_path)
    ok, detail = chat.send_image("", b"GIF89a" + b"\x00" * 20, mime="image/gif")
    assert ok is False
    assert "未出现" in detail
