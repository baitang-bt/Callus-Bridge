"""Paste a GIF into WeChat and dump newest bubbles for SendImage diagnosis."""

import os
import subprocess
import time
from pathlib import Path

from agent import chat as ch
from agent import geometry
from agent import input as inputmod
from agent.ui import UI_LOCK


def main() -> None:
    """Hold GIF on clipboard, Ctrl+V+Enter, print message snapshots."""
    path = Path("/tmp/paste_probe.gif")
    chat_name = os.environ.get("CALLUS_DEBUG_CHAT") or "文件传输助手"
    os.environ["DISPLAY"] = os.environ.get("DISPLAY") or ":77"
    ch._last_xclip_proc = None
    proc, err = ch._clipboard_hold_image(path, "image/gif")
    print("hold", err, "pid", getattr(proc, "pid", None), flush=True)
    targets = subprocess.run(
        ["xclip", "-selection", "clipboard", "-o", "-t", "TARGETS"],
        capture_output=True,
        timeout=3,
        env=os.environ.copy(),
    )
    print("TARGETS", targets.stdout, "rc", targets.returncode, flush=True)
    live = ch._resolve_live_xclip(path)
    print("live_after_targets", None if live is None else live.pid, flush=True)

    UI_LOCK.acquire(timeout=20)
    try:
        ok, detail = ch.open_chat(chat_name)
        print("open_chat", ok, detail, flush=True)
        rect = geometry.node_physical_rect("text", chat_name)
        print("rect", rect, flush=True)
        if rect:
            x, y, w, h = rect
            inputmod.click_at(x + w // 2, y + h // 2)
            time.sleep(0.3)
            inputmod.chord("Control_L", "v")
            time.sleep(1.0)
            _name, msgs = ch.list_messages(chat_name, limit=8)
            print(
                "before_enter",
                [
                    (m.get("kind"), m.get("content_type"), (m.get("text") or "")[:40])
                    for m in msgs[-5:]
                ],
                flush=True,
            )
            inputmod.tap_key("Return")
            time.sleep(1.5)
            _name, msgs = ch.list_messages(chat_name, limit=12)
            print(
                "after_enter",
                [
                    (
                        m.get("kind"),
                        m.get("content_type"),
                        (m.get("text") or "")[:40],
                        ch.selflog.is_own(chat_name, (m.get("text") or "").strip()),
                    )
                    for m in msgs[-8:]
                ],
                flush=True,
            )
    finally:
        UI_LOCK.release()
        ch._finish_xclip(proc)
        if live is not None and live is not proc:
            ch._finish_xclip(live)
    print("done", flush=True)


if __name__ == "__main__":
    main()
