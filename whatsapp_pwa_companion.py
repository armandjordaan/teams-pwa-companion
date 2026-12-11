#!/usr/bin/env python3
"""
KDE Plasma System Tray, Taskbar Badge & Message/Call Alert Companion for WhatsApp Web Chrome PWA.

Fixes three gaps in Google Chrome's Linux PWA implementation on Kubuntu / KDE Plasma Wayland:
1. Renders a live KDE System Tray icon (StatusNotifierItem) with a dynamic unread badge count
   and click-to-focus / launch support via KWin's Wayland D-Bus API (plus X11/Hyprland/Sway/GNOME fallbacks).
2. Publishes com.canonical.Unity.LauncherEntry D-Bus signals so KDE's Icons-Only Task Manager
   displays the native unread count badge on the WhatsApp Web taskbar icon.
3. Watches both AT-SPI/KWin window titles and Chrome desktop notifications from web.whatsapp.com
   to play audible PipeWire alerts (on both laptop speakers and headphones) whenever new messages
   or calls arrive.
"""

import gzip
import json
import logging
import logging.handlers
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from PyQt6.QtCore import QRect, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

PWA_APP_ID = "hnpfjngllnobngcgfapefoaidbinmjnm"
PWA_DESKTOP_ID = f"chrome-{PWA_APP_ID}-Default.desktop"
PWA_DESKTOP_URI = f"application://{PWA_DESKTOP_ID}"
ICON_PATH = (
    Path.home()
    / f".local/share/icons/hicolor/128x128/apps/chrome-{PWA_APP_ID}-Default.png"
)

# Strip Chrome's trailing status annotations (e.g. " – Audio playing - High memory usage - 877 MB")
CHROME_STATUS_SUFFIX_RE = re.compile(
    r"\s+[–-]\s+(?:Audio playing|Audio muted|High|Memory|Using).*$"
)

# WhatsApp Web prefixes its page title with "(N) WhatsApp" when unread messages exist.
# Strictly anchored to the start (or optional legacy KWin app caption prefix).
UNREAD_LEADING_RE = re.compile(r"^(?:WhatsApp Web\s*-\s*)?\((\d[\d,]*)\)")
UNREAD_SUFFIX_RE = re.compile(
    r"^(?:WhatsApp(?:\s+Web)?|web\.whatsapp\.com)\s*\((\d[\d,]*)\)", re.IGNORECASE
)

WHATSAPP_ORIGINS = (
    "web.whatsapp.com",
    PWA_APP_ID,
)

CALL_KEYWORDS = (
    "incoming voice call",
    "incoming video call",
    "incoming call",
    "is calling",
    "calling you",
)

# Distinct from Teams (dialog-information) and Outlook (message)
MESSAGE_SOUND_CANDIDATES = [
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
    "/usr/share/sounds/freedesktop/stereo/message.oga",
]
CALL_SOUND_CANDIDATES = [
    "/usr/share/sounds/freedesktop/stereo/phone-incoming-call.oga",
    "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
]


def clean_chrome_title(name: str) -> str:
    """Remove Chrome's audio/memory suffix from an AT-SPI frame title."""
    return CHROME_STATUS_SUFFIX_RE.sub("", name or "").strip()


def parse_unread_count(title: str) -> int | None:
    """Extract an explicit unread count from a WhatsApp PWA window/page title, or None if absent."""
    if not title:
        return None
    clean = clean_chrome_title(title)
    m = UNREAD_LEADING_RE.search(clean) or UNREAD_SUFFIX_RE.search(clean)
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None


def is_whatsapp_pwa_title(name: str) -> bool:
    """Return True if an AT-SPI/WM frame title belongs to the WhatsApp Web PWA (not a regular Chrome tab)."""
    if not name or name.endswith("Google Chrome"):
        return False
    clean = clean_chrome_title(name)
    stripped = re.sub(
        r"^(?:WhatsApp Web\s*-\s*)?(?:\(\d[\d,]*\)\s*)?", "", clean
    ).strip()
    stripped = re.sub(r"\s*\(\d[\d,]*\)$", "", stripped).strip()
    return stripped in ("WhatsApp", "WhatsApp Web", "web.whatsapp.com")


# --- Notification log: one JSON line per matched desktop notification, rotated daily ---
NOTIFICATION_LOG_NAME = "whatsapp"
NOTIFICATION_LOG_RETENTION_DAYS = 30
NOTIFICATION_LOG_DIR = (
    Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    / "pwa-companions"
)
_ARCHIVE_DATE_RE = re.compile(r"\.(\d{4}-\d{2}-\d{2})\.gz$")


def _finalize_pending(pending: str, dest: str) -> None:
    """Gzip a rotated-out log (<dest>.pending) into <dest> via a temp file + rename."""
    if os.path.exists(dest):
        # <dest> only ever appears fully written, so the pending copy is redundant.
        os.remove(pending)
        return
    tmp = dest + ".tmp"
    try:
        with open(pending, "rb") as src, gzip.open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.chmod(tmp, 0o600)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)  # never leave a partial copy of message text behind
        except OSError:
            pass
        raise
    os.remove(pending)


def _recover_and_prune(log_dir: Path, log_name: str) -> None:
    """Finish interrupted rotations, drop stray temp files and enforce the 30-day limit.

    Retention is judged by the YYYY-MM-DD in the archive *name* (the day the messages
    arrived), not by file mtime, because rotation only happens on the next write.
    """
    prefix = f"{log_name}-notifications.log."
    try:
        names = os.listdir(log_dir)
    except OSError:
        return
    cutoff = (datetime.now() - timedelta(days=NOTIFICATION_LOG_RETENTION_DAYS)).date()
    for fname in names:
        if not fname.startswith(prefix):
            continue
        path = os.path.join(log_dir, fname)
        try:
            if fname.endswith(".tmp"):
                os.remove(path)
                continue
            if fname.endswith(".gz.pending"):
                path = path[: -len(".pending")]
                _finalize_pending(path + ".pending", path)
                fname = fname[: -len(".pending")]
            m = _ARCHIVE_DATE_RE.search(fname)
            if m and datetime.strptime(m.group(1), "%Y-%m-%d").date() < cutoff:
                os.remove(path)
        except (OSError, ValueError):
            pass


class _PrivateTimedRotatingFileHandler(logging.handlers.TimedRotatingFileHandler):
    """Daily handler whose (re)opened log file is always mode 0600."""

    def _open(self):
        stream = super()._open()
        try:
            os.chmod(self.baseFilename, 0o600)
        except OSError:
            pass
        return stream


def _setup_notification_logger() -> logging.Logger:
    """File logger at ~/.local/state/pwa-companions/whatsapp-notifications.log.

    Rotates at local midnight; each archive is gzipped as <log>.YYYY-MM-DD.gz and the
    newest 30 are kept (and anything older than 30 days is pruned). Files are 0600
    because notification bodies contain message text. Failure to open the log must
    never break the daemon, so errors fall back to no logging.
    """
    logger = logging.getLogger("whatsapp.notifications")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        NOTIFICATION_LOG_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(NOTIFICATION_LOG_DIR, 0o700)
        log_path = NOTIFICATION_LOG_DIR / f"{NOTIFICATION_LOG_NAME}-notifications.log"
        _recover_and_prune(NOTIFICATION_LOG_DIR, NOTIFICATION_LOG_NAME)
        handler = _PrivateTimedRotatingFileHandler(
            log_path,
            when="midnight",
            backupCount=NOTIFICATION_LOG_RETENTION_DAYS,
            encoding="utf-8",
        )

        def _namer(name: str) -> str:
            return name + ".gz"

        def _rotator(source: str, dest: str) -> None:
            # Idempotent and crash-safe: move the live log aside atomically first (so the
            # "already rolled over" early return in doRollover can never see a leftover
            # live log), then compress it. A leftover .pending is finished on the next
            # rollover or at startup.
            pending = dest + ".pending"
            if os.path.exists(source) and os.path.getsize(source) == 0:
                os.remove(source)  # a day with no notifications gets no archive
            elif os.path.exists(source):
                if os.path.exists(pending):
                    with open(source, "rb") as src, open(pending, "ab") as dst:
                        shutil.copyfileobj(src, dst)
                    os.remove(source)
                else:
                    os.replace(source, pending)
            if os.path.exists(pending):
                _finalize_pending(pending, dest)
            _recover_and_prune(NOTIFICATION_LOG_DIR, NOTIFICATION_LOG_NAME)

        handler.namer = _namer
        handler.rotator = _rotator
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    except Exception as exc:
        print(
            f"[whatsapp-pwa-companion] Notification log disabled: {exc}",
            file=sys.stderr,
        )
        logger.addHandler(logging.NullHandler())
    return logger


NOTIFICATION_LOGGER = _setup_notification_logger()


def maintain_notification_log() -> None:
    """Hourly housekeeping: archive a live log that has sat idle past the retention
    window (rotation otherwise only happens on the next write) and prune old archives."""
    try:
        for handler in NOTIFICATION_LOGGER.handlers:
            if not isinstance(handler, _PrivateTimedRotatingFileHandler):
                continue
            handler.acquire()
            try:
                age = time.time() - os.stat(handler.baseFilename).st_mtime
                if age > NOTIFICATION_LOG_RETENTION_DAYS * 86400:
                    handler.doRollover()
            except FileNotFoundError:
                pass
            finally:
                handler.release()
        _recover_and_prune(NOTIFICATION_LOG_DIR, NOTIFICATION_LOG_NAME)
    except Exception as exc:
        print(f"[whatsapp-pwa-companion] Notification log maintenance failed: {exc}", file=sys.stderr)


def log_notification(app_name: str, summary: str, body: str, hints: dict, kind: str):
    """Append one matched notification to the daily-rotated log (never raises)."""
    try:
        NOTIFICATION_LOGGER.info(
            json.dumps(
                {
                    "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
                    "app": app_name,
                    "origin": str(hints.get("x-kde-origin-name") or ""),
                    "desktop_entry": str(hints.get("desktop-entry") or ""),
                    "summary": summary,
                    "body": body,
                    "kind": kind,
                },
                ensure_ascii=False,
            )
        )
    except Exception:
        pass


class UnityLauncherBridge(dbus.service.Object):
    """Emits com.canonical.Unity.LauncherEntry signals so KDE Task Manager shows unread badges."""

    def __init__(self, bus: dbus.SessionBus):
        super().__init__(bus, "/com/canonical/unity/launcherentry/whatsapp_pwa")

    @dbus.service.signal(
        dbus_interface="com.canonical.Unity.LauncherEntry",
        signature="sa{sv}",
    )
    def Update(self, app_uri: str, properties: dict):
        pass

    def set_badge(self, count: int, urgent: bool = False):
        safe_count = max(0, int(count))
        props = {
            "count": dbus.Int64(safe_count),
            "count-visible": dbus.Boolean(safe_count > 0),
            "urgent": dbus.Boolean(urgent),
        }
        self.Update(PWA_DESKTOP_URI, props)


class WhatsAppPwaCompanion:
    def __init__(self, app: QApplication):
        self.app = app
        DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SessionBus()
        self.launcher_bridge = UnityLauncherBridge(self.bus)

        self.last_unread_count = -1
        self.last_window_title = ""
        self.last_match_id: str | None = None
        self.title_count_supported = False
        self.dismissed_title_count: int | None = None
        self.notification_unread_count = 0
        self.last_message_sound_time = 0.0
        self.last_call_sound_time = 0.0
        self.last_notification_key = ""
        self.last_notification_time = 0.0

        self.base_pixmap = self._load_base_pixmap()
        self.tray = QSystemTrayIcon()
        self.tray.setToolTip("WhatsApp Web (PWA) — Waiting for window...")
        self.tray.activated.connect(self._on_tray_activated)

        self.menu = QMenu()
        self.status_action = QAction("WhatsApp PWA: Checking...", self.menu)
        self.status_action.setEnabled(False)
        self.menu.addAction(self.status_action)
        self.menu.addSeparator()

        focus_action = QAction("Focus / Launch WhatsApp PWA", self.menu)
        focus_action.triggered.connect(self.focus_or_launch_whatsapp)
        self.menu.addAction(focus_action)

        self.auto_focus_call_action = QAction(
            "Auto-Focus WhatsApp on Incoming Call", self.menu
        )
        self.auto_focus_call_action.setCheckable(True)
        self.auto_focus_call_action.setChecked(True)
        self.menu.addAction(self.auto_focus_call_action)

        self.speaker_alert_action = QAction(
            "Play Alerts on Laptop Speakers + Headphones", self.menu
        )
        self.speaker_alert_action.setCheckable(True)
        self.speaker_alert_action.setChecked(True)
        self.menu.addAction(self.speaker_alert_action)

        clear_badge_action = QAction("Clear Unread Badge Count", self.menu)
        clear_badge_action.triggered.connect(self.clear_unread_count)
        self.menu.addAction(clear_badge_action)

        self.menu.addSeparator()
        test_msg_action = QAction("Test New Message Alert", self.menu)
        test_msg_action.triggered.connect(self.send_test_message_alert)
        self.menu.addAction(test_msg_action)

        test_call_action = QAction("Test Incoming Call Alert", self.menu)
        test_call_action.triggered.connect(self.send_test_call_alert)
        self.menu.addAction(test_call_action)

        self.menu.addSeparator()
        quit_action = QAction("Quit Companion", self.menu)
        quit_action.triggered.connect(self.quit)
        self.menu.addAction(quit_action)

        self.tray.setContextMenu(self.menu)
        self._update_tray_icon(0)
        self.tray.show()

        self._setup_notification_monitor()

        self.poll_timer = QTimer()
        self.poll_timer.timeout.connect(self.poll_kwin_window)
        self.poll_timer.start(1000)
        self.poll_kwin_window()

    def _load_base_pixmap(self) -> QPixmap:
        if ICON_PATH.exists():
            pixmap = QPixmap(str(ICON_PATH))
            if not pixmap.isNull():
                return pixmap.scaled(
                    128,
                    128,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
        pixmap = QPixmap(128, 128)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#25D366"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(8, 8, 112, 112, 24, 24)
        painter.setPen(QColor("#FFFFFF"))
        font = QFont("Sans Serif", 58, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(QRect(0, 0, 128, 128), Qt.AlignmentFlag.AlignCenter, "W")
        painter.end()
        return pixmap

    def _update_tray_icon(self, unread_count: int):
        canvas = QPixmap(self.base_pixmap)
        if unread_count > 0:
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            badge_text = str(unread_count) if unread_count < 100 else "99+"
            badge_w = 58 if len(badge_text) == 1 else 74
            badge_h = 58
            rect = QRect(128 - badge_w - 2, 128 - badge_h - 2, badge_w, badge_h)

            painter.setBrush(QColor("#D92B2B"))
            painter.setPen(QColor("#FFFFFF"))
            painter.drawRoundedRect(rect, 28, 28)

            font = QFont(
                "Sans Serif", 28 if len(badge_text) < 3 else 22, QFont.Weight.Bold
            )
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, badge_text)
            painter.end()

        self.tray.setIcon(QIcon(canvas))

    def _apply_unread_count(
        self, count: int, clean_title: str, urgent: bool = False
    ):
        safe_count = max(0, int(count))
        self.last_unread_count = safe_count
        self._update_tray_icon(safe_count)
        self.launcher_bridge.set_badge(safe_count, urgent=urgent)

        label = clean_title or "WhatsApp Web"
        self.status_action.setText(f"Unread: {safe_count} | {label[:48]}")
        self.tray.setToolTip(f"WhatsApp Web (PWA)\nUnread: {safe_count}\n{label}")

    def _setup_notification_monitor(self):
        """Listen for Chrome notifications from web.whatsapp.com via D-Bus eavesdropping."""
        try:
            self.bus.add_match_string(
                "type='method_call',interface='org.freedesktop.Notifications',member='Notify',eavesdrop='true'"
            )
            self.bus.add_message_filter(self._on_dbus_message)
        except Exception as exc:
            print(
                f"[whatsapp-pwa-companion] Notification eavesdrop setup warning: {exc}",
                file=sys.stderr,
            )

    def _on_dbus_message(self, bus, message):
        if (
            message.get_interface() == "org.freedesktop.Notifications"
            and message.get_member() == "Notify"
        ):
            # Return HANDLED for eavesdropped method_call copies so libdbus does not
            # auto-reply UnknownMethod to the caller (plasmashell still receives its copy).
            is_eavesdropped = (
                message.get_type() == dbus.lowlevel.MESSAGE_TYPE_METHOD_CALL
                and message.get_destination() != self.bus.get_unique_name()
            )
            result = (
                dbus.lowlevel.HANDLER_RESULT_HANDLED
                if is_eavesdropped
                else dbus.lowlevel.HANDLER_RESULT_NOT_YET_HANDLED
            )

            if message.get_sender() == self.bus.get_unique_name():
                return result

            args = message.get_args_list()
            if len(args) >= 7:
                app_name = str(args[0] or "")
                summary = str(args[3] or "")
                body = str(args[4] or "")
                raw_actions = list(args[5] or [])
                actions = " ".join(str(a) for a in raw_actions)
                hints = args[6] if isinstance(args[6], dict) else {}

                # Ignore notifications generated by any PWA companion daemon
                if (
                    hints.get("x-pwa-companion")
                    or hints.get("x-whatsapp-pwa-companion")
                    or hints.get("x-outlook-pwa-companion")
                    or hints.get("x-teams-pwa-companion")
                    or app_name
                    in ("WhatsApp Companion", "Outlook Companion", "Teams Companion")
                ):
                    return result

                # Match origin strictly against metadata (never summary/body) so e.g. an
                # Outlook/Teams message mentioning web.whatsapp.com never triggers WhatsApp.
                origin_lower = str(hints.get("x-kde-origin-name") or "").lower()
                desktop_lower = str(hints.get("desktop-entry") or "").lower()
                app_lower = app_name.lower()
                content_lower = f"{summary}\n{body}\n{actions}".lower()

                if origin_lower:
                    is_whatsapp = (
                        any(origin in origin_lower for origin in WHATSAPP_ORIGINS)
                        or "whatsapp" in origin_lower
                    )
                else:
                    is_whatsapp = (
                        PWA_APP_ID in desktop_lower
                        or "whatsapp" in desktop_lower
                        or "whatsapp" in app_lower
                    )
                if not is_whatsapp:
                    return result

                now = time.time()
                dedupe_key = f"{summary}:{body}"
                if (
                    dedupe_key == self.last_notification_key
                    and now - self.last_notification_time < 3.0
                ):
                    return result
                self.last_notification_key = dedupe_key
                self.last_notification_time = now

                log_notification(
                    app_name,
                    summary,
                    body,
                    hints,
                    "call"
                    if any(k in content_lower for k in CALL_KEYWORDS)
                    else "message",
                )
                if any(k in content_lower for k in CALL_KEYWORDS):
                    self._play_sound(kind="call")
                    self.launcher_bridge.set_badge(
                        max(0, self.last_unread_count), urgent=True
                    )
                    if self.auto_focus_call_action.isChecked():
                        self.focus_or_launch_whatsapp()
                else:
                    self._play_sound(kind="message")
                    if not self.title_count_supported:
                        self.notification_unread_count += 1
                        clean_title = (
                            clean_chrome_title(self.last_window_title) or "WhatsApp Web"
                        )
                        self._apply_unread_count(
                            self.notification_unread_count,
                            clean_title,
                            urgent=True,
                        )
            return result
        return dbus.lowlevel.HANDLER_RESULT_NOT_YET_HANDLED

    def _atspi_whatsapp_title(self) -> str | None:
        """Return the WhatsApp Web PWA page title via AT-SPI (required on Chrome 157+)."""
        try:
            import gi

            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi

            desktop = Atspi.get_desktop(0)
            for i in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(i)
                if not app or "chrome" not in (app.get_name() or "").lower():
                    continue
                for j in range(app.get_child_count()):
                    win = app.get_child_at_index(j)
                    name = (win.get_name() or "") if win else ""
                    if is_whatsapp_pwa_title(name):
                        return clean_chrome_title(name)
        except Exception:
            pass
        return None

    def _find_whatsapp_window(self) -> tuple[str | None, str | None]:
        """
        Discover the WhatsApp Web PWA window title and backend handle across Linux desktops:
        1. KDE Plasma (Wayland & X11): org.kde.KWin /WindowsRunner D-Bus (+ AT-SPI page title)
        2. X11 / XWayland (XFCE, Cinnamon, MATE, GNOME Xorg, i3): wmctrl / xdotool
        3. Hyprland / Sway Wayland compositors: hyprctl / swaymsg
        4. GNOME Wayland / Generic AT-SPI2 accessibility bus: gi.repository.Atspi
        """
        # 1. KDE Plasma KWin D-Bus
        try:
            runner = self.bus.get_object("org.kde.KWin", "/WindowsRunner")
            iface = dbus.Interface(runner, "org.kde.krunner1")
            matches = iface.Match("WhatsApp")
            pwa_title = None
            pwa_match_id = None
            for match in matches:
                text = str(match[1])
                match_id = str(match[0])
                if text == "WhatsApp Web":
                    pwa_title = text
                    pwa_match_id = f"kwin:{match_id}"
                    break
                if is_whatsapp_pwa_title(text):
                    pwa_title = text
                    pwa_match_id = f"kwin:{match_id}"
            if pwa_title:
                # Chrome 157+ reports only "WhatsApp Web" as the KWin caption.
                # Read the live page title from AT-SPI whenever KWin lacks an unread count.
                if parse_unread_count(pwa_title) is None:
                    atspi_title = self._atspi_whatsapp_title()
                    if atspi_title:
                        pwa_title = atspi_title
                return pwa_title, pwa_match_id
        except Exception:
            pass

        # 2. X11 / XWayland via wmctrl
        wmctrl = shutil.which("wmctrl")
        if wmctrl:
            try:
                out = subprocess.check_output(
                    [wmctrl, "-l"], text=True, stderr=subprocess.DEVNULL, timeout=1.0
                )
                for line in out.splitlines():
                    parts = line.split(None, 3)
                    if len(parts) >= 4 and is_whatsapp_pwa_title(parts[3]):
                        return parts[3], f"wmctrl:{parts[0]}"
            except Exception:
                pass

        # 3. X11 / XWayland via xdotool
        xdotool = shutil.which("xdotool")
        if xdotool:
            try:
                out = subprocess.check_output(
                    [xdotool, "search", "--name", "WhatsApp"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                )
                for win_id in out.splitlines():
                    win_id = win_id.strip()
                    if win_id:
                        title = subprocess.check_output(
                            [xdotool, "getwindowname", win_id],
                            text=True,
                            stderr=subprocess.DEVNULL,
                            timeout=1.0,
                        ).strip()
                        if is_whatsapp_pwa_title(title):
                            return title, f"xdotool:{win_id}"
            except Exception:
                pass

        # 4. Hyprland Wayland compositor
        if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
            try:
                import json

                out = subprocess.check_output(
                    ["hyprctl", "clients", "-j"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                )
                for client in json.loads(out):
                    title = str(client.get("title") or "")
                    if is_whatsapp_pwa_title(title):
                        addr = str(client.get("address") or "")
                        return title, f"hyprland:{addr}"
            except Exception:
                pass

        # 5. Sway Wayland compositor
        if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
            try:
                out = subprocess.check_output(
                    ["swaymsg", "-t", "get_tree"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                )
                for m in re.finditer(r'"name":\s*"([^"]*(?:WhatsApp|whatsapp)[^"]*)"', out):
                    candidate = m.group(1)
                    if is_whatsapp_pwa_title(candidate):
                        return candidate, "sway:whatsapp"
            except Exception:
                pass

        # 6. GNOME Wayland / Generic AT-SPI2 fallback
        if os.environ.get("XDG_CURRENT_DESKTOP", "").upper() != "KDE":
            atspi_title = self._atspi_whatsapp_title()
            if atspi_title:
                return atspi_title, "atspi:whatsapp"

        return None, None

    def poll_kwin_window(self):
        """Poll the active desktop window manager / AT-SPI for the live Chrome WhatsApp PWA title."""
        pwa_title, pwa_match_id = self._find_whatsapp_window()

        if not pwa_title:
            if self.last_unread_count != -1:
                self.last_unread_count = -1
                self.notification_unread_count = 0
                self.dismissed_title_count = None
                self._update_tray_icon(0)
                self.launcher_bridge.set_badge(0)
            self.last_match_id = None
            self.last_window_title = ""
            self.status_action.setText("WhatsApp PWA: Window not open")
            self.tray.setToolTip("WhatsApp Web (PWA) — Not running (click to launch)")
            return

        self.last_match_id = pwa_match_id
        clean_title = clean_chrome_title(pwa_title)

        parsed = parse_unread_count(pwa_title)
        if parsed is not None:
            self.title_count_supported = True
            self.notification_unread_count = 0
            unread_count = parsed
        elif self.title_count_supported:
            unread_count = 0
        else:
            unread_count = self.notification_unread_count

        # If the user clicked "Clear Unread Badge Count", hold displayed badge at 0 until count changes
        if self.title_count_supported and self.dismissed_title_count is not None:
            if unread_count == self.dismissed_title_count:
                self.last_window_title = pwa_title
                return
            self.dismissed_title_count = None

        if unread_count != self.last_unread_count or pwa_title != self.last_window_title:
            increased = (
                self.last_unread_count >= 0 and unread_count > self.last_unread_count
            )
            self.last_window_title = pwa_title
            self._apply_unread_count(unread_count, clean_title, urgent=increased)

            if increased and self.title_count_supported:
                self._play_sound(kind="message")
                self._send_desktop_notification(
                    summary=f"WhatsApp: {unread_count} unread message(s)",
                    body=clean_title,
                    critical=False,
                )

    def clear_unread_count(self):
        self.notification_unread_count = 0
        clean_title = clean_chrome_title(self.last_window_title) or "WhatsApp Web"
        if self.title_count_supported:
            self.dismissed_title_count = max(0, self.last_unread_count)
            self._update_tray_icon(0)
            self.launcher_bridge.set_badge(0, urgent=False)
            self.status_action.setText(f"Unread: 0 (cleared) | {clean_title[:40]}")
            self.tray.setToolTip(
                f"WhatsApp Web (PWA)\nUnread: 0 (cleared)\n{clean_title}"
            )
        else:
            self._apply_unread_count(0, clean_title, urgent=False)

    def _send_desktop_notification(
        self, summary: str, body: str, critical: bool = False
    ):
        try:
            notif_obj = self.bus.get_object(
                "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
            )
            notif_iface = dbus.Interface(notif_obj, "org.freedesktop.Notifications")
            hints = {
                "urgency": dbus.Byte(2 if critical else 1),
                "desktop-entry": dbus.String(PWA_DESKTOP_ID.removesuffix(".desktop")),
                "x-pwa-companion": dbus.Boolean(True),
                "x-whatsapp-pwa-companion": dbus.Boolean(True),
            }
            timeout = 0 if critical else 8000
            notif_iface.Notify(
                "WhatsApp Companion",
                dbus.UInt32(0),
                str(ICON_PATH) if ICON_PATH.exists() else "mail-message-new",
                summary,
                body,
                dbus.Array([], signature="s"),
                dbus.Dictionary(hints, signature="sv"),
                dbus.Int32(timeout),
            )
        except Exception as exc:
            print(
                f"[whatsapp-pwa-companion] Failed to send notification: {exc}",
                file=sys.stderr,
            )

    def _get_audio_sinks(self) -> list[str]:
        """Return all PipeWire/PulseAudio output sink names (e.g. laptop speakers + USB headset)."""
        pactl = shutil.which("pactl")
        if not pactl:
            return []
        try:
            out = subprocess.check_output(
                [pactl, "list", "sinks", "short"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            sinks = []
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1].startswith("alsa_output."):
                    sinks.append(parts[1])
            return sinks
        except Exception:
            return []

    def _play_sound(self, kind: str = "message", force: bool = False):
        """
        Play an audible PipeWire/PulseAudio alert across all active audio sinks:
        - kind="message": message-new-instant.oga (distinct from Teams & Outlook)
        - kind="call":    phone-incoming-call.oga (telephone ringtone)
        """
        now = time.time()
        if not force:
            if kind == "call":
                if now - self.last_call_sound_time < 5.0:
                    return
                self.last_call_sound_time = now
            else:
                if now - self.last_message_sound_time < 3.0:
                    return
                self.last_message_sound_time = now

        pw_play = shutil.which("pw-play")
        paplay = shutil.which("paplay")
        if not pw_play and not paplay:
            return

        candidates = (
            CALL_SOUND_CANDIDATES if kind == "call" else MESSAGE_SOUND_CANDIDATES
        )
        chosen_sound = next((s for s in candidates if os.path.exists(s)), None)
        if not chosen_sound:
            return

        sinks = self._get_audio_sinks() if self.speaker_alert_action.isChecked() else []
        if sinks:
            for sink in sinks:
                cmd = (
                    [pw_play, f"--target={sink}", chosen_sound]
                    if pw_play
                    else [paplay, f"--device={sink}", chosen_sound]
                )
                subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        else:
            player = pw_play or paplay
            subprocess.Popen(
                [player, chosen_sound],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _find_chrome_binary(self) -> str:
        for candidate in (
            "/opt/google/chrome/google-chrome",
            "google-chrome-stable",
            "google-chrome",
            "chromium-browser",
            "chromium",
        ):
            resolved = shutil.which(candidate)
            if resolved:
                return resolved
        return "/opt/google/chrome/google-chrome"

    def focus_or_launch_whatsapp(self):
        if not self.title_count_supported and self.notification_unread_count > 0:
            self.clear_unread_count()

        # 1. Try KDE KWin WindowsRunner D-Bus
        try:
            runner = self.bus.get_object("org.kde.KWin", "/WindowsRunner")
            iface = dbus.Interface(runner, "org.kde.krunner1")
            matches = iface.Match("WhatsApp")
            target_id = (
                self.last_match_id.removeprefix("kwin:")
                if self.last_match_id and self.last_match_id.startswith("kwin:")
                else None
            )
            for match in matches:
                text = str(match[1])
                if text == "WhatsApp Web":
                    target_id = str(match[0])
                    break
                if is_whatsapp_pwa_title(text):
                    target_id = str(match[0])
            if target_id:
                iface.Run(target_id, "")
                return
        except Exception:
            pass

        # 2. Try X11 wmctrl / xdotool activation
        if self.last_match_id and self.last_match_id.startswith("wmctrl:"):
            win_id = self.last_match_id.removeprefix("wmctrl:")
            wmctrl = shutil.which("wmctrl")
            if wmctrl:
                subprocess.Popen(
                    [wmctrl, "-i", "-a", win_id],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
        elif self.last_match_id and self.last_match_id.startswith("xdotool:"):
            win_id = self.last_match_id.removeprefix("xdotool:")
            xdotool = shutil.which("xdotool")
            if xdotool:
                subprocess.Popen(
                    [xdotool, "windowactivate", win_id],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return

        # 3. Try Hyprland / Sway native focus commands
        if self.last_match_id and self.last_match_id.startswith("hyprland:"):
            addr = self.last_match_id.removeprefix("hyprland:")
            subprocess.Popen(
                ["hyprctl", "dispatch", "focuswindow", f"address:{addr}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        elif self.last_match_id == "sway:whatsapp":
            subprocess.Popen(
                ["swaymsg", '[title="WhatsApp"] focus'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return

        # 4. Universal fallback (GNOME Wayland + launching when closed)
        subprocess.Popen(
            [
                self._find_chrome_binary(),
                "--profile-directory=Default",
                f"--app-id={PWA_APP_ID}",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.focus_or_launch_whatsapp()

    def send_test_message_alert(self):
        self._play_sound(kind="message", force=True)
        self._send_desktop_notification(
            summary="WhatsApp: New message received",
            body="Test audible WhatsApp message alert (laptop speakers + headphones).",
            critical=False,
        )

    def send_test_call_alert(self):
        self._play_sound(kind="call", force=True)
        self._send_desktop_notification(
            summary="WhatsApp: Incoming call",
            body="Test incoming WhatsApp call alert.",
            critical=True,
        )
        if self.auto_focus_call_action.isChecked():
            self.focus_or_launch_whatsapp()

    def quit(self):
        self.launcher_bridge.set_badge(0, urgent=False)
        self.app.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("WhatsApp PWA Companion")
    _log_maintenance_timer = QTimer()
    _log_maintenance_timer.timeout.connect(maintain_notification_log)
    _log_maintenance_timer.start(3600 * 1000)
    _companion = WhatsAppPwaCompanion(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
