"""会话与消息：把无障碍树解析成结构化数据（服务内部实现）。

界面里的两个关键容器（都是按名字定位，不靠坐标、不靠索引）：
    [list] '会话'   -> 每个 [list item] 是一个会话
    [list] '消息'   -> 每个 [list item] 要么是时间分隔，要么是一条消息

会话项的文本形如（\\n 分隔）：
    文件传输助手\\n剪贴板方案验证：…\\n13:32\\n
    1145\\n已置顶\\n[10条] \\n杨依菁 11.16: 国企单位坐落于此\\n15:12\\n
    土豆方块纯生存服\\n已置顶\\n\\n\\n消息免打扰\\n
所以解析要能容忍空行（空行本身表示「没有预览」）。
"""
import hashlib
import re
import time

from . import geometry, input as inputmod
from . import selflog
from .accessibility import named_rects
from .update_dialog import UPDATE_TITLE_RE, pick_update_close_rect
from .ui import synchronized

TIME_RE = re.compile(r"^\s*(\d{1,2}:\d{2}|昨天|星期[一二三四五六日天]|\d{1,2}月\d{1,2}日|\d{4}年\d{1,2}月\d{1,2}日)\s*$")
UNREAD_RE = re.compile(r"\[(\d+)条\]")
FLAG_PINNED = "已置顶"
FLAG_MUTED = "消息免打扰"

CHAT_LIST = "会话"
MESSAGE_LIST = "消息"
SEARCH_BOX = "搜索"
NAV_CHAT_TAB = "微信"   # 左侧导航的第一个页签，会话列表只在它下面

# 每个会话上一次观测到的消息条数，用于判断列表是否还在渲染
_last_count = {}


# ---------------------------------------------------------------------------
# 底层：按角色+名字取节点
# ---------------------------------------------------------------------------
def _node(role, name_needle, want_visible=True):
    node, _frame = geometry.find_node(role, name_needle, want_visible)
    return node


def _children(node):
    out = []
    if node is None:
        return out
    try:
        for i in range(node.childCount):
            out.append(node.getChildAtIndex(i))
    except Exception:
        pass
    return out


def _item_text(node):
    """list item 的文本：name 和 Text 接口都可能承载，取信息量大的那个。"""
    from .accessibility import text_of
    name = ""
    try:
        name = node.name or ""
    except Exception:
        pass
    body = text_of(node)
    return body if len(body) > len(name) else name


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------
def parse_chat_item(raw):
    parts = [p.strip() for p in raw.split("\n")]
    while parts and not parts[-1]:
        parts.pop()
    if not parts:
        return None
    name = parts[0]
    rest = parts[1:]

    pinned = any(FLAG_PINNED in p for p in parts)
    muted = any(FLAG_MUTED in p for p in parts)

    unread = 0
    time_text = ""
    preview_lines = []
    for p in rest:
        if not p or p in (FLAG_PINNED, FLAG_MUTED):
            continue
        m = UNREAD_RE.search(p)
        if m:
            unread = int(m.group(1))
            p = UNREAD_RE.sub("", p).strip()
            if not p:
                continue
        if TIME_RE.match(p) and not time_text:
            time_text = p.strip()
            continue
        preview_lines.append(p)

    return {
        "name": name,
        "last_message": " ".join(preview_lines).strip(),
        "last_time": time_text,
        "unread_count": unread,
        "pinned": pinned,
        "muted": muted,
    }


@synchronized
def list_chats():
    """会话列表。

    注意：会话列表只在「微信」页签下才存在。如果用户（或上一次调用）
    切到了通讯录/收藏等页面，这里会**自动切回微信页**再读，
    而不是静默返回空列表 —— 静默返回空是排查成本最高的一类错误。
    """
    container = _node("list", CHAT_LIST)
    if container is None:
        if not _activate_chat_tab():
            return []
        container = _node("list", CHAT_LIST)
        if container is None:
            return []

    chats = []
    for it in _children(container):
        try:
            if it.getRoleName() != "list item":
                continue
        except Exception:
            continue
        parsed = parse_chat_item(_item_text(it))
        if parsed:
            chats.append(parsed)
    return chats


def _activate_chat_tab():
    """切回「微信」页签（会话列表只在它下面）。返回是否成功。"""
    rect = geometry.node_physical_rect("push button", NAV_CHAT_TAB)
    if rect is None:
        return False
    x, y, w, h = rect
    inputmod.click_at(x + w // 2, y + h // 2)
    time.sleep(0.6)
    return True


# ---------------------------------------------------------------------------
# 内容类型：微信把非文本消息渲染成**带标记的占位文本**，据此判定类型。
# 消息列表里有些是纯占位（没有方括号），所以做全等匹配，
# 避免把用户真的打出「图片」两个字误判成图片消息。
# ---------------------------------------------------------------------------
CONTENT_MARKERS = (
    ("[图片]", "image"), ("[视频]", "video"), ("[文件]", "file"),
    ("[语音]", "voice"), ("[位置]", "location"), ("[链接]", "link"),
    ("[音乐]", "music"), ("[动画表情]", "emotion"), ("[表情]", "emotion"),
    ("[合并转发]", "merge"), ("[聊天记录]", "chatrecord"),
    ("[个人名片]", "card"), ("[名片]", "card"), ("[笔记]", "note"),
    ("[小程序]", "miniapp"), ("[转账]", "transfer"), ("[红包]", "redpacket"),
    ("[引用]", "quote"), ("[视频号]", "channels"), ("[接龙]", "solitaire"),
    ("[直播]", "live"),
)

PLAIN_CONTENT = (
    ("动画表情", "emotion"), ("图片", "image"), ("视频", "video"),
    ("语音", "voice"), ("位置", "location"), ("文件", "file"),
    ("音乐", "music"), ("链接", "link"), ("名片", "card"), ("笔记", "note"),
)


def classify_content(text):
    """返回内容类型字符串（默认 text）。"""
    t = (text or "").strip()
    for mark, kind in CONTENT_MARKERS:
        if t.startswith(mark):
            return kind
    for mark, kind in PLAIN_CONTENT:
        if t == mark:
            return kind
    return "text"


# ---------------------------------------------------------------------------
# 消息
# ---------------------------------------------------------------------------
@synchronized
def current_chat():
    """当前打开的会话名：输入框是「可编辑文本节点」且其名字就是会话名。

    用 find_first 提前退出，避免为此展开整棵树 —— walk_all 一次要几百毫秒，
    而这里只关心一个节点。
    """
    from .accessibility import find_first

    def is_input(n):
        return (n.getRoleName() == "text"
                and "editable" in _states(n)
                and (n.name or "") not in ("", SEARCH_BOX))

    node = find_first(is_input)
    return (node.name or "") if node is not None else ""


def _states(node):
    from .accessibility import state_flags
    return state_flags(node)


def _message_items():
    container = _node("list", MESSAGE_LIST)
    out = []
    for it in _children(container):
        try:
            if it.getRoleName() != "list item":
                continue
        except Exception:
            continue
        out.append(_item_text(it))
    return out


@synchronized
def list_messages(chat="", limit=0):
    """解析指定会话的消息列表。

    若指定了 chat 且它不是当前打开的会话，会先打开它 —— 微信的界面
    一次只渲染一个会话，不先打开就读不到。这是读取的必要前置动作。
    """
    if chat and chat != current_chat():
        ok, detail = open_chat(chat)
        if not ok:
            # 绝不能忽略失败：否则会把「当前会话」的消息贴上目标会话名返回，
            # 调用方据此操作就可能在错误的会话里发消息。
            raise RuntimeError(f"打开会话 {chat!r} 失败：{detail}")
    chat = chat or current_chat()
    items = _wait_message_list()
    # index 必须是**绝对位置**：它会用于后续的消息级操作（右键复制等），
    # 而 bubble_rect 按绝对位置取节点。这里若用截断后的序号，limit 一小于
    # 总数就会错位 —— 表现为「操作到了另一条消息」，实测踩到过。
    offset = 0
    if limit and len(items) > limit:
        offset = len(items) - limit
        items = items[offset:]

    messages = []
    bucket = ""          # 最近一个时间分隔，作为消息的时间归属
    seen_in_bucket = {}  # 同一时间桶内同文消息的去重计数
    for i, raw in enumerate(items):
        idx = offset + i
        raw = raw.replace("\u00a0", " ")
        if not raw.strip():
            continue
        if TIME_RE.match(raw) and "\n" not in raw:
            kind = "TIME"
            text, sender = raw.strip(), ""
            bucket = text
        elif raw.strip() in ("以下为新消息",) or raw.strip().startswith("你撤回"):
            kind = "SYSTEM"
            text, sender = raw.strip(), ""
        else:
            kind = "TEXT"
            sender, text = "", raw.strip()
            # 群聊里 item 常形如 "发送者\n正文"（拒绝 [链接] 等伪昵称）
            if "\n" in raw:
                from .sender_name import is_plausible_sender_name

                first, rest = raw.split("\n", 1)
                cand = first.strip()
                if is_plausible_sender_name(cand) and rest.strip():
                    sender, text = cand, rest.strip()
        quote_text = ""
        quote_sender = ""
        content_type = "system"
        if kind == "TEXT":
            from .quote_parse import parse_quote_message

            # Prefer full list-item raw (may include cite chrome stripped from text).
            parts = parse_quote_message(raw) or parse_quote_message(text)
            if parts is not None:
                content_type = "quote"
                quote_text = parts.quote_text
                quote_sender = parts.quote_sender
                if parts.body.strip():
                    text = parts.body.strip()
            else:
                content_type = classify_content(text)
        # ID 刻意不用序号：序号会随列表滚动而漂移，导致「全部变成新消息」。
        # 用 会话+时间桶+正文+桶内出现次数，窗口不变时保持稳定。
        key = (bucket, text)
        n = seen_in_bucket.get(key, 0)
        seen_in_bucket[key] = n + 1
        mid = hashlib.sha1(f"{chat}|{bucket}|{text}|{n}".encode()).hexdigest()[:16]
        messages.append({
            "id": mid, "chat": chat, "sender": sender, "text": text,
            "time_text": raw.strip() if kind == "TIME" else "",
            "kind": kind, "index": idx,
            "content_type": content_type,
            "quote_text": quote_text,
            "quote_sender": quote_sender,
        })
    return chat, messages


# 群聊头部形如 "名称(14)"；单聊只有名称
HEADER_MEMBER_RE = re.compile(r"^(.+?)\((\d+)\)$")


def chat_header_info(chat):
    """当前会话的类型与成员数。

    群聊头部会显示「名称(成员数)」—— 这是白拿的数据，之前一直没取。
    非群聊没有这个后缀，返回 chat_type='single'、member_count=0。
    """
    info = {"chat_type": "single", "member_count": 0}
    try:
        from .accessibility import walk_all
        for node in walk_all(only_visible=True):
            nm = (node.get("name") or "").strip()
            m = HEADER_MEMBER_RE.match(nm)
            if m and m.group(1).strip() == (chat or "").strip():
                info["member_count"] = int(m.group(2))
                info["chat_type"] = "group"
                return info
    except Exception:
        pass
    # 公众号会话名是服务号名，无法从头部区分；这里如实返回 single
    return info


POPUP_MIN_AREA = 120 * 80      # 弹出层判据：与主窗口不同的可见窗口

def _foreign_windows():
    """除主窗口外的可见 X11 窗口（菜单 / 对话框 / 设置面板等）。"""
    try:
        wins = geometry.x11_windows()
    except Exception:
        return []
    if len(wins) <= 1:
        return []
    main = max(wins, key=lambda w: w["w"] * w["h"])
    return [w for w in wins
            if w["id"] != main["id"] and w["w"] * w["h"] >= POPUP_MIN_AREA]


def _update_changelog_present():
    """无障碍树里是否还能看到版本更新日志标题。"""
    try:
        for role, name, _rect in named_rects():
            if role == "label" and UPDATE_TITLE_RE.match((name or "").strip()):
                return True
    except Exception:
        return False
    return False


def _dismiss_update_changelog():
    """点掉版本更新日志弹层。成功点击返回 True。"""
    try:
        rect = pick_update_close_rect(named_rects())
    except Exception:
        return False
    if rect is None:
        return False
    x, y, w, h = rect
    inputmod.click_at(x + w // 2, y + h // 2)
    time.sleep(0.6)
    return True


def _popup_guard():
    """确保界面处于「只有主窗口」的已知状态，否则返回错误说明。

    为什么必须这样：点击坐标是按无障碍节点算的，但**弹层是独立窗口且盖在上面**，
    X 会把点击投递给最顶层窗口 —— 于是「点会话列表」会打到弹层上的某个位置。
    实测就是这样从设置面板里点到过「退出登录」。

    版本更新日志是另一种坑：它是**主窗口内的层**，不算独立窗口，Esc 也关不掉，
    且树里有两个「关闭」（标题栏那个会直接退出登录），所以先按位置精确点掉它。
    """
    from . import input as inputmod
    extra = _foreign_windows()
    if not extra and not _update_changelog_present():
        return None
    for _ in range(3):
        _dismiss_update_changelog()
        inputmod.tap_key("Escape")
        time.sleep(0.5)
        extra = _foreign_windows()
        if not extra and not _update_changelog_present():
            return None
    if _update_changelog_present():
        return "界面有挡路的版本更新日志，已放弃操作"
    labels = ", ".join(f"0x{w['id']:x}({w['w']}x{w['h']})" for w in extra[:3])
    return f"界面有挡路弹层，已放弃操作：{labels}"


def _modal_present():
    """界面上是否有挡路的模态确认框。

    有弹窗时继续点击/输入会把操作打到弹窗上 —— 轻则无效，重则误触
    （实测遇到过「确定退出登录？」）。所以宁可直接失败并如实报告。
    """
    try:
        from .accessibility import walk_all
        names = {n["name"] for n in walk_all(only_visible=True)}
        return "确定" in names and "取消" in names
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 动作
# ---------------------------------------------------------------------------
@synchronized
def open_chat(name):
    """点开指定会话。返回 (ok, detail)。"""
    blocked = _popup_guard()
    if blocked:
        return False, blocked
    if name and name == current_chat():
        return True, "已经是当前会话"
    container = _node("list", CHAT_LIST)
    for it in _children(container):
        try:
            if it.getRoleName() != "list item":
                continue
        except Exception:
            continue
        parsed = parse_chat_item(_item_text(it))
        if parsed and parsed["name"] == name:
            rect = geometry.node_physical_rect("list item", name)
            if rect is None:
                continue
            x, y, w, h = rect
            inputmod.click_at(x + w // 2, y + h // 2)
            time.sleep(0.6)
            return True, f"已打开 {name}"
    return False, f"未找到会话 {name!r}"


@synchronized
def input_box_node():
    """消息输入框节点：可编辑文本节点，且名字不是搜索框。

    微信把「当前会话名」作为输入框的 a11y name，搜索框则固定叫「搜索」。
    """
    name = current_chat()
    if not name:
        return None
    node, _frame = geometry.find_node("text", name)
    return node


@synchronized
def input_text():
    """输入框里当前的内容（用于发送后校验）。"""
    from .accessibility import text_of
    node = input_box_node()
    return "" if node is None else text_of(node)


@synchronized
def send_text(chat, text):
    """发送文本，并**校验是否真的发出去了**。

    微信按回车发送失败时不会有任何提示（例如焦点丢失、回车被吞），
    所以不能发完就当成功：回车后检查输入框是否已清空，没清空就重试一次。
    """
    blocked = _popup_guard()
    if blocked:
        return False, blocked

    if chat:
        ok, detail = open_chat(chat)
        if not ok:
            return False, detail

    target = chat or current_chat()

    # 定位输入框并聚焦（用比例映射，无静态坐标）
    rect = geometry.node_physical_rect("text", target)
    if rect is None:
        return False, "找不到输入框"
    x, y, w, h = rect
    inputmod.click_at(x + w // 2, y + h // 2)
    time.sleep(0.3)

    inputmod.type_text(text)
    time.sleep(0.3)

    for attempt in (1, 2):
        inputmod.tap_key("Return")
        # 给界面一点时间提交
        for _ in range(6):
            time.sleep(0.3)
            if not input_text().strip():
                selflog.remember(target, text)   # 供监听端溯源「这是自己发的」
                return True, f"已发送 {len(text)} 个字符到 {target}"

    return False, f"消息似乎没有发出（输入框仍有内容），目标 {target}"


def _sniff_image_mime(data: bytes, mime: str = "") -> tuple[str, str]:
    """Return (mime, suffix) from declared mime or magic bytes."""
    declared = (mime or "").strip().lower()
    if declared in {"image/gif", "image/png", "image/jpeg", "image/jpg", "image/webp"}:
        if declared == "image/jpg":
            declared = "image/jpeg"
        suffix = {
            "image/gif": ".gif",
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
        }[declared]
        return declared, suffix
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return "application/octet-stream", ".bin"


# Last xclip holder we started; finish by that PID only (never pkill -f).
_last_xclip_proc = None

# UI sections for SendImage must not hold the lock longer than this.
_SEND_IMAGE_LOCK_BUDGET_S = 20.0


class _XclipHolder:
    """Track one xclip child PID (xclip 0.13 forks; Popen only sees the parent).

    pid<=0 means no process to clean (clipboard manager already owns the data).
    """

    def __init__(self, pid: int):
        self.pid = int(pid)

    def poll(self):
        """None while alive; 0 after the process has exited (or pid<=0)."""
        import os

        if self.pid <= 0:
            return 0
        try:
            os.kill(self.pid, 0)
            return None
        except OSError:
            return 0

    def kill(self) -> None:
        """SIGKILL this holder PID only."""
        import os
        import signal

        if self.pid <= 0:
            return
        try:
            os.kill(self.pid, signal.SIGKILL)
        except OSError:
            pass

    def wait(self, timeout=None):
        """Wait until this PID exits; raise TimeoutExpired when still alive."""
        import os
        import subprocess

        if self.pid <= 0:
            return 0
        deadline = None if timeout is None else (time.time() + float(timeout))
        while True:
            try:
                exited_pid, _status = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                # Not our child (xclip reparented after fork); fall back to kill check.
                if self.poll() is not None:
                    return 0
                exited_pid = 0
            if exited_pid == self.pid:
                return 0
            if deadline is not None and time.time() >= deadline:
                raise subprocess.TimeoutExpired(f"xclip:{self.pid}", timeout)
            time.sleep(0.05)


def _x_display_env() -> dict:
    """Env for X clients; prefer existing DISPLAY, else Callus Xvfb :77."""
    import os

    env = os.environ.copy()
    env["DISPLAY"] = (env.get("DISPLAY") or "").strip() or ":77"
    return env


def _find_xclip_by_path(path, *, exclude_pid: int = 0):
    """Return the newest live xclip -i <path> PID, else None."""
    from pathlib import Path

    needle = str(path).encode()
    proc_root = Path("/proc")
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return None
    matches: list[int] = []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == exclude_pid:
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        parts = raw.split(b"\0")
        # Exact argv shape: … xclip … -i <path>
        base = Path(parts[0].decode(errors="replace")).name if parts and parts[0] else ""
        if base != "xclip":
            continue
        try:
            i_at = parts.index(b"-i")
        except ValueError:
            continue
        if i_at + 1 >= len(parts) or parts[i_at + 1] != needle:
            continue
        matches.append(pid)
    if not matches:
        return None
    # Newest PID wins (surviving fork child after parents exit).
    return max(matches)


def _finish_xclip(proc) -> None:
    """Wait briefly for one xclip PID after paste; kill that PID if needed."""
    global _last_xclip_proc
    import subprocess

    if proc is None:
        return
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if _last_xclip_proc is proc:
        _last_xclip_proc = None


def _spawn_xclip(path, mime: str):
    """Popen xclip (no -loops) and resolve the forked holder PID.

    xclip 0.13 forks: the parent exits immediately; the child holds CLIPBOARD.
    Omit -loops so WeChat probing cannot burn a finite request budget before
    Ctrl+V. Caller must finish the returned holder after paste (or on failure).
    """
    import subprocess
    import threading

    env = _x_display_env()
    holder: dict = {}
    path_s = str(path)

    def _start() -> None:
        """Spawn xclip in a helper thread so the caller can bound wait time."""
        try:
            holder["proc"] = subprocess.Popen(
                [
                    "xclip",
                    "-selection",
                    "clipboard",
                    "-t",
                    mime,
                    "-i",
                    path_s,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
        except OSError as exc:
            holder["error"] = str(exc)

    thread = threading.Thread(target=_start, name="xclip-start", daemon=True)
    thread.start()
    thread.join(timeout=5)
    if thread.is_alive():
        stuck = holder.get("proc")
        if stuck is not None:
            try:
                stuck.kill()
            except OSError:
                pass
        return None, "xclip 启动超时（X/剪贴板无响应）"
    if "error" in holder:
        return None, f"xclip 写入剪贴板失败: {holder['error']}"
    parent = holder.get("proc")
    if parent is None:
        return None, "xclip 写入剪贴板失败: 未启动"

    # xclip 0.13 forks: wait for the parent to exit, then resolve the child.
    # Never treat a still-living parent as the holder — it may exit a moment
    # later and leave us tracking a dead PID while the child serves CLIPBOARD.
    deadline = time.time() + 2.0
    while time.time() < deadline and parent.poll() is None:
        time.sleep(0.05)
    try:
        parent.wait(timeout=0.2)
    except subprocess.TimeoutExpired:
        pass

    child_pid = None
    while time.time() < deadline:
        child_pid = _find_xclip_by_path(path_s, exclude_pid=parent.pid)
        if child_pid is not None:
            break
        # No fork (unusual builds): parent itself is still the holder.
        if parent.poll() is None and _find_xclip_by_path(path_s) == parent.pid:
            child_pid = parent.pid
            break
        time.sleep(0.05)
    if child_pid is None:
        child_pid = _find_xclip_by_path(path_s, exclude_pid=parent.pid)
    if child_pid is None and parent.poll() is None:
        child_pid = parent.pid
    if child_pid is None:
        return None, "xclip 写入剪贴板失败: 找不到持有进程"
    return _XclipHolder(child_pid), ""


def _resolve_live_xclip(path, *, exclude_pid: int = 0):
    """Return a holder for a still-live xclip cmdline match, else None."""
    pid = _find_xclip_by_path(path, exclude_pid=exclude_pid)
    if pid is None:
        return None
    holder = _XclipHolder(pid)
    if holder.poll() is not None:
        return None
    # Confirm cmdline still looks like our holder (PID reuse guard).
    if _find_xclip_by_path(path, exclude_pid=exclude_pid) != pid:
        return None
    return holder


def _clipboard_readback_ok(path, mime: str) -> bool:
    """True when CLIPBOARD yields the same bytes we asked xclip to hold."""
    import subprocess

    try:
        expected = path.read_bytes() if hasattr(path, "read_bytes") else open(path, "rb").read()
    except OSError:
        return False
    try:
        out = subprocess.run(
            [
                "xclip",
                "-selection",
                "clipboard",
                "-o",
                "-t",
                mime,
            ],
            capture_output=True,
            timeout=3,
            env=_x_display_env(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0 and out.stdout == expected


def _clipboard_hold_image(path, mime: str):
    """Start xclip holding an image until we kill that PID after paste.

    Runs outside UI_LOCK. Returns (holder, "") or (None, error). Success
    requires a matching clipboard readback; the holder PID is re-resolved
    after readback so transient fork parents are not tracked.
    """
    global _last_xclip_proc

    # Drop only our previous holder so a stuck owner cannot block us.
    if _last_xclip_proc is not None:
        _finish_xclip(_last_xclip_proc)

    proc, err = _spawn_xclip(path, mime)
    if proc is None:
        return None, err
    # Confirm the X selection actually serves our bytes (not an empty CM).
    if not _clipboard_readback_ok(path, mime):
        _finish_xclip(proc)
        # Readback can still succeed via a clipboard manager after our PID moved.
        live = _resolve_live_xclip(path)
        if live is not None:
            _finish_xclip(live)
        return None, "xclip 写入剪贴板失败: 回读内容不匹配"

    # Re-resolve after readback: xclip may have double-forked; track the survivor.
    live = _resolve_live_xclip(path, exclude_pid=0)
    if live is None:
        _send_image_log(f"holder gone after readback old_pid={proc.pid}; CM may own clip")
        _finish_xclip(proc)
        live = _XclipHolder(0)
    elif live.pid != proc.pid:
        _send_image_log(f"holder pid moved {proc.pid} -> {live.pid}")
        # Do not kill the stale parent pid if it already exited; only drop ref.
        if _last_xclip_proc is proc:
            _last_xclip_proc = None
    _last_xclip_proc = live
    return live, ""


def _clipboard_set_image(path, mime: str) -> tuple[bool, str]:
    """Load an image into CLIPBOARD (hold until caller finishes the xclip PID)."""
    proc, err = _clipboard_hold_image(path, mime)
    if proc is None:
        return False, err
    return True, "ok"


def _send_image_log(msg: str) -> None:
    """Append one send_image progress line (visible in agent.log)."""
    import sys

    print(f"[send_image] {msg}", file=sys.stderr, flush=True)


def _image_success_markers(mime: str) -> tuple[str, ...]:
    """Placeholder texts WeChat shows for a pasted GIF vs still image.

    Clipboard GIF paste becomes a normal image bubble (图片), not a sticker
    emotion; still accept emotion placeholders when the client uses them.
    """
    if mime == "image/gif":
        return ("[动画表情]", "[表情]", "[图片]", "图片")
    return ("[图片]", "图片")


def _image_success_types(mime: str) -> frozenset[str]:
    """content_type values that count as a successful paste for this mime."""
    if mime == "image/gif":
        return frozenset({"emotion", "image"})
    return frozenset({"image"})


def _confirm_image_bubble(chat: str, mime: str, *, timeout: float = 4.0) -> bool:
    """True when the newest text bubble looks like our pasted image/emotion."""
    markers = _image_success_markers(mime)
    want_types = _image_success_types(mime)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            _name, msgs = list_messages(chat, limit=12)
        except RuntimeError:
            time.sleep(0.3)
            continue
        texts = [m for m in msgs if m.get("kind") == "TEXT"]
        if texts:
            latest = texts[-1]
            body = (latest.get("text") or "").strip()
            ctype = (latest.get("content_type") or "").strip().lower()
            matched = ctype in want_types or any(mark in body for mark in markers)
            # body in markers covers AT placeholders (图片) that selflog may miss.
            if matched and (selflog.is_own(chat, body) or body in markers):
                return True
        time.sleep(0.35)
    return False


def _acquire_ui_lock(budget_s: float) -> bool:
    """Try to take UI_LOCK within budget_s; False means do not block forever."""
    from .ui import UI_LOCK

    return bool(UI_LOCK.acquire(timeout=budget_s))


def send_image(chat, data: bytes, mime: str = ""):
    """Paste an image/GIF from the clipboard into the open chat and send it.

    UI lock is only held for open_chat / click / paste / confirm — not while
    starting xclip — so a clipboard hang cannot starve SubmitLogin or SendText.
    Success requires the newest bubble to look like an emotion/image.
    """
    from .ui import UI_LOCK

    payload = bytes(data or b"")
    if not payload:
        return False, "图片数据为空"
    resolved_mime, suffix = _sniff_image_mime(payload, mime)
    if resolved_mime == "application/octet-stream":
        return False, "无法识别图片格式"

    from .capture import MEDIA_DIR

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MEDIA_DIR / f"send_{int(time.time() * 1000)}{suffix}"
    try:
        tmp.write_bytes(payload)
    except OSError as exc:
        return False, f"写临时图片失败: {exc}"

    xclip_proc = None
    target = chat or ""
    try:
        if not _acquire_ui_lock(_SEND_IMAGE_LOCK_BUDGET_S):
            return False, "发图等待界面锁超时（避免阻塞登录）"
        try:
            blocked = _popup_guard()
            if blocked:
                return False, blocked
            if chat:
                _send_image_log(f"open_chat {chat!r}")
                ok, detail = open_chat(chat)
                if not ok:
                    return False, detail
            target = chat or current_chat()
            _send_image_log(
                f"target={target!r} mime={resolved_mime} bytes={len(payload)}"
            )
        finally:
            UI_LOCK.release()

        # Outside UI_LOCK: xclip must never block login / watch / send_text.
        _send_image_log("starting xclip")
        xclip_proc, detail = _clipboard_hold_image(tmp, resolved_mime)
        if xclip_proc is None:
            return False, detail
        _send_image_log("clipboard ready; pasting")

        if not _acquire_ui_lock(_SEND_IMAGE_LOCK_BUDGET_S):
            return False, "发图粘贴等待界面锁超时（避免阻塞登录）"
        try:
            target = chat or current_chat()
            rect = geometry.node_physical_rect("text", target)
            if rect is None:
                return False, "找不到输入框"
            x, y, w, h = rect
            try:
                inputmod.click_at(x + w // 2, y + h // 2)
                time.sleep(0.25)
                inputmod.chord("Control_L", "v")
                time.sleep(0.45)
                inputmod.tap_key("Return")
                time.sleep(0.6)
            except Exception as exc:
                return False, f"发图失败（X/输入）: {exc}"
            markers = _image_success_markers(resolved_mime)
            for mark in markers:
                selflog.remember(target, mark)
            if not _confirm_image_bubble(target, resolved_mime):
                _send_image_log("confirm failed: bubble missing")
                return (
                    False,
                    "剪贴板已写入但微信未出现表情/图片",
                )
            _send_image_log(f"sent ok markers={markers}")
            return True, f"已粘贴发送图片到 {target} ({resolved_mime})"
        finally:
            UI_LOCK.release()
    finally:
        _finish_xclip(xclip_proc)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


@synchronized
def _wait_message_list(timeout=6.0, settle=2):
    """等消息列表渲染稳定后再解析。

    刚打开会话时列表是渐进渲染的，立刻解析会读到半截 ——
    实测中这会让订阅者把历史消息当成新消息。

    优化：记住每个会话上一次的条数，稳态下第一次读就能判定「没在变」，
    省掉重复的整树遍历（每次遍历要几百毫秒）。
    """
    chat = current_chat()
    last = None
    stable = 0
    t0 = time.time()
    while time.time() - t0 < timeout:
        items = _message_items()
        if last is None and _last_count.get(chat) == len(items):
            # 与上次观测一致，说明没在渲染
            _last_count[chat] = len(items)
            return items
        if len(items) == last:
            stable += 1
            if stable >= settle:
                _last_count[chat] = len(items)
                return items
        else:
            stable = 0
            last = len(items)
        time.sleep(0.25)
    items = _message_items()
    _last_count[chat] = len(items)
    return items
