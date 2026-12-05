"""The client's visible widgets, for the toolchain's checks (GET /widgets on the control server).

A widget a command's click path uses has an objectName, the desktop equivalent of a page
element's stable id; a path names it as ``#name``. Each record gives the widget's box in screen
pixels, its class, its text if it shows one, its font size in pixels, whether it takes input and
whether its text is cut off, and whether a click at its centre reaches it ("reachable": false
when a scrolled parent clips it there, or another widget or window covers it). Menu entries (a menu bar's menus, an open menu's actions) are
records too, named by their QAction's objectName. Nothing here is shown to the model, which sees the screenshot alone.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontMetrics, QTextDocument
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QLabel,
    QLineEdit,
    QMenu,
    QMenuBar,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)


def _plain(text: str) -> str:
    """A label's text as shown: text with markup without its markup."""
    if "<" in text and ">" in text:
        document = QTextDocument()
        document.setHtml(text)
        return document.toPlainText()
    return text


def _text(widget: QWidget) -> str | None:
    if isinstance(widget, QLabel):
        return (
            _plain(widget.text())
            if widget.textFormat() != Qt.TextFormat.PlainText
            else widget.text()
        )
    if isinstance(widget, (QAbstractButton, QLineEdit)):
        return widget.text()
    if isinstance(widget, QPlainTextEdit):
        return widget.toPlainText()
    if isinstance(widget, QTextEdit):
        return widget.toPlainText()
    return None


def _truncated(widget: QWidget, text: str | None) -> bool:
    """A single-line label or button whose text is wider than its box."""
    if not text or isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)):
        return False
    if isinstance(widget, QLabel) and widget.wordWrap():
        return False
    width = QFontMetrics(widget.font()).horizontalAdvance(text.split("\n")[0])
    return width > widget.contentsRect().width() + 1


def _reaches(target: QWidget, point: QPoint) -> bool:
    """Whether a click at `point` (screen pixels) lands on `target` or a widget inside it.

    A widget transparent for mouse events (a named point marking part of another widget) passes
    its clicks to what is under it; it is reached when the click lands on one of its ancestors.
    """
    hit = QApplication.widgetAt(point)
    if hit is None:
        return False
    if target.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
        ancestor = target.parentWidget()
        while ancestor is not None:
            if ancestor is hit:
                return True
            ancestor = ancestor.parentWidget()
    while hit is not None:
        if hit is target:
            return True
        hit = hit.parentWidget()
    return False


def _font_px(widget: QWidget) -> float:
    font = widget.font()
    if font.pixelSize() > 0:
        return float(font.pixelSize())
    return font.pointSizeF() * widget.logicalDpiY() / 72.0


def widget_tree() -> dict:
    records = []
    for top in QApplication.topLevelWidgets():
        if not top.isVisible() or top.objectName() == "__benchmark_render_fence":
            continue
        for widget in [top, *top.findChildren(QWidget)]:
            if not widget.isVisible() or widget.width() <= 0 or widget.height() <= 0:
                continue
            origin = widget.mapToGlobal(QPoint(0, 0))
            text = _text(widget)
            records.append(
                {
                    "name": widget.objectName(),
                    "class": type(widget).__name__,
                    "box": [origin.x(), origin.y(), widget.width(), widget.height()],
                    "text": text,
                    "font_px": round(_font_px(widget), 2),
                    "enabled": widget.isEnabled(),
                    "input": widget.focusPolicy() != Qt.FocusPolicy.NoFocus
                    or isinstance(widget, QAbstractButton),
                    "truncated": _truncated(widget, text),
                    "reachable": _reaches(
                        widget,
                        origin + QPoint(widget.width() // 2, widget.height() // 2),
                    ),
                    "window": top.objectName() or type(top).__name__,
                }
            )
    for bar_or_menu in [*QApplication.topLevelWidgets(), *_menu_bars()]:
        if isinstance(bar_or_menu, (QMenu, QMenuBar)) and bar_or_menu.isVisible():
            records += _actions(bar_or_menu)
    return {"ok": True, "widgets": records}


def _menu_bars() -> list:
    bars = []
    for top in QApplication.topLevelWidgets():
        if top.isVisible():
            bars += top.findChildren(QMenuBar)
    return bars


def _actions(owner) -> list[dict]:
    """The entries of a menu bar or an open menu, with their boxes on screen."""
    records = []
    for action in owner.actions():
        if action.isSeparator() or not action.isVisible():
            continue
        rect = owner.actionGeometry(action)
        if rect.isEmpty():
            continue
        origin = owner.mapToGlobal(rect.topLeft())
        text = action.text().replace("&", "")
        records.append(
            {
                "name": action.objectName(),
                "class": "QAction",
                "box": [origin.x(), origin.y(), rect.width(), rect.height()],
                "text": text,
                "font_px": round(_font_px(owner), 2),
                "enabled": action.isEnabled(),
                "input": True,
                "truncated": False,
                "reachable": _reaches(
                    owner, origin + QPoint(rect.width() // 2, rect.height() // 2)
                ),
                "window": owner.objectName() or type(owner).__name__,
            }
        )
    return records
