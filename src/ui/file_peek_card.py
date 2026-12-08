"""Hover peek card for quick inspection of files and folders inside a box."""

from datetime import datetime
import os
import time

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QVBoxLayout

from src.ui.style_helper import StyleHelper

_TEXT_EXTS = {".txt", ".md", ".log", ".csv", ".json", ".py", ".ini", ".yaml", ".yml"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


def _format_size(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{int(num_bytes)} B"


def _format_age(mtime: float) -> tuple[str, str]:
    delta = max(0.0, time.time() - mtime)
    stamp = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
    if delta < 86_400:
        return stamp, "今日新收"
    days = int(delta // 86_400)
    if days >= 7:
        return stamp, f"已静置 {days} 天"
    return stamp, f"{days} 天前"


def inspect_peek_payload(path: str, max_items: int = 5) -> dict:
    """Build lightweight preview metadata without blocking the UI thread."""
    title = os.path.basename(path) or path
    try:
        stat = os.stat(path)
    except OSError:
        return {"kind": "file", "title": title, "meta": "项目已移动或不可访问", "lines": [], "badge": ""}

    stamp, age_badge = _format_age(stat.st_mtime)
    if os.path.isdir(path):
        lines = []
        total = 0
        capped = False
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    total += 1
                    if len(lines) < max_items:
                        prefix = "[目录] " if entry.is_dir(follow_symlinks=False) else ""
                        lines.append(f"{prefix}{entry.name}")
                    if total >= 100:
                        capped = True
                        break
        except OSError:
            return {"kind": "dir", "title": title, "meta": "无法读取目录内容", "lines": [], "badge": age_badge}
        count_text = "99+ 项" if capped else f"{total} 项"
        extra = f"… 还有 {total - len(lines)} 项" if not capped and total > len(lines) else ("… 仅展示前 5 项" if capped else "")
        if total == 0:
            lines = ["空文件夹 · 可随时清理"]
        return {
            "kind": "dir",
            "title": title,
            "meta": f"文件夹 · {count_text} · {stamp}",
            "lines": lines,
            "extra": extra,
            "badge": "空" if total == 0 else f"+{count_text}",
        }

    ext = os.path.splitext(title)[1].casefold()
    size_text = _format_size(stat.st_size)
    meta = f"{(ext[1:].upper() + ' 文件') if ext else '文件'} · {size_text} · {stamp}"
    if ext in _IMAGE_EXTS:
        return {"kind": "image", "title": title, "meta": meta, "lines": [], "extra": "", "badge": age_badge}
    if ext in _TEXT_EXTS and stat.st_size <= 256 * 1024:
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as stream:
                raw = stream.read(480)
            lines = [line.strip() for line in raw.splitlines() if line.strip()][:5]
            return {"kind": "text", "title": title, "meta": meta, "lines": lines, "extra": "", "badge": age_badge}
        except OSError:
            pass
    return {"kind": "file", "title": title, "meta": meta, "lines": [], "extra": "双击打开 · 空格快速预览", "badge": age_badge}


class FilePeekCard(QFrame):
    """Non-activating floating peek card shown on item hover."""

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedWidth(252)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self._title = QLabel()
        self._title.setWordWrap(True)
        self._meta = QLabel()
        self._meta.setWordWrap(True)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignCenter)
        self._preview.hide()
        self._body = QLabel()
        self._body.setWordWrap(True)
        self._body.hide()
        self._extra = QLabel()
        self._extra.hide()

        for widget in (self._title, self._meta, self._preview, self._body, self._extra):
            layout.addWidget(widget)

    def _apply_theme(self):
        theme = StyleHelper.theme()
        self.setStyleSheet(
            f"FilePeekCard {{ background: {theme.bg_hover}; border: 1px solid {theme.border_color}; "
            f"border-radius: 10px; }}"
        )
        self._title.setStyleSheet(f"color: {theme.text_primary}; font-size: 12px; font-weight: 600; background: transparent;")
        self._meta.setStyleSheet(f"color: {theme.text_muted}; font-size: 11px; background: transparent;")
        self._body.setStyleSheet(f"color: {theme.text_secondary}; font-size: 11px; background: transparent;")
        self._extra.setStyleSheet(f"color: {theme.text_muted}; font-size: 10px; background: transparent;")

    def show_for(self, path: str, anchor_global_rect: QRect):
        self._apply_theme()
        payload = inspect_peek_payload(path)
        badge = f"  [{payload['badge']}]" if payload.get("badge") else ""
        self._title.setText(payload["title"])
        self._meta.setText(payload["meta"] + badge)

        self._preview.hide()
        self._preview.clear()
        if payload["kind"] == "image":
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if reader.canRead() and size.isValid():
                reader.setScaledSize(size.scaled(QSize(224, 132), Qt.KeepAspectRatio))
                image = reader.read()
                if not image.isNull():
                    self._preview.setPixmap(QPixmap.fromImage(image))
                    self._preview.show()

        if payload["lines"]:
            self._body.setText("\n".join(payload["lines"]))
            self._body.show()
        else:
            self._body.hide()

        if payload.get("extra"):
            self._extra.setText(payload["extra"])
            self._extra.show()
        else:
            self._extra.hide()

        self.adjustSize()
        self._place_near(anchor_global_rect)
        self.show()

    def _place_near(self, rect: QRect):
        screen = QApplication.screenAt(rect.center()) or QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = rect.right() + 10
        if x + self.width() > area.right():
            x = rect.left() - self.width() - 10
        x = max(area.left() + 4, min(x, area.right() - self.width() - 4))
        y = max(area.top() + 4, min(rect.top(), area.bottom() - self.height() - 4))
        self.move(QPoint(x, y))
