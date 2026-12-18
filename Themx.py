# ba_meta require api 9

"""Themx Calculator for BombSquad / Ballistica API 9.

Install this file as Themx.py in the game's user mods folder.
"""

from __future__ import annotations

import ast
import math
import operator

import babase
import bascenev1 as bs
import bauiv1 as bui
import bauiv1lib.party as party


_AUTHOR_TEXT = "این مود توسط Themx بهرام ساخته شده است با تشکر."
_calculator_window = None
_original_party_init = None


def _safe_eval(node):
    """Evaluate basic arithmetic only; never execute arbitrary Python."""
    binary_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
    }

    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        if type(node.value) in (int, float):
            return node.value
        raise ValueError("Invalid value")
    if isinstance(node, ast.BinOp):
        op = binary_ops.get(type(node.op))
        if op is None:
            raise ValueError("Unsupported operator")
        result = op(_safe_eval(node.left), _safe_eval(node.right))
        if not math.isfinite(float(result)) or abs(result) > 1e100:
            raise ValueError("Result out of range")
        return result
    if isinstance(node, ast.UnaryOp):
        value = _safe_eval(node.operand)
        if isinstance(node.op, ast.UAdd):
            return value
        if isinstance(node.op, ast.USub):
            return -value
    raise ValueError("Invalid expression")


class ThemxCalculatorWindow(bui.Window):
    """Themx calculator window."""

    def __init__(self):
        self._expr = "0"
        self._last_expression = None
        self._last_result = None
        self._just_calculated = False
        self._info_root = None

        width = 580
        height = 660
        root = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(width, height),
            scale=0.95,
            color=(0.16, 0.16, 0.16),
            transition="in_scale",
            stack_offset=(0, 0),
        )
        super().__init__(root_widget=root)
        self._root_widget = root

        bui.textwidget(
            parent=root,
            position=(24, 590),
            size=(210, 42),
            text="Themx",
            color=(0.91, 0.90, 0.86),
            scale=1.15,
            h_align="left",
            v_align="center",
        )
        bui.buttonwidget(
            parent=root,
            position=(518, 588),
            size=(42, 42),
            label="X",
            color=(0.28, 0.28, 0.27),
            textcolor=(0.95, 0.94, 0.90),
            on_activate_call=self.close,
        )
        bui.buttonwidget(
            parent=root,
            position=(466, 588),
            size=(42, 42),
            label="?",
            color=(0.28, 0.28, 0.27),
            textcolor=(0.95, 0.94, 0.90),
            on_activate_call=self.show_info,
        )

        # Center the expression directly above the 2 key.
        self._display = bui.textwidget(
            parent=root,
            position=(90, 488),
            size=(260, 72),
            text=self._expr,
            color=(1.0, 1.0, 1.0),
            scale=1.25,
            h_align="center",
            v_align="center",
        )

        # Conventional calculator order: 1-2-3, then 4-5-6, then 7-8-9.
        keys = [
            ("1", 28, 386), ("2", 160, 386), ("3", 292, 386), ("+", 424, 386),
            ("4", 28, 292), ("5", 160, 292), ("6", 292, 292), ("−", 424, 292),
            ("7", 28, 198), ("8", 160, 198), ("9", 292, 198), ("×", 424, 198),
            ("C", 28, 104), ("0", 160, 104), (".", 292, 104), ("÷", 424, 104),
        ]
        for label, x, y in keys:
            bui.buttonwidget(
                parent=root,
                position=(x, y),
                size=(120, 76),
                label=label,
                color=(0.82, 0.81, 0.77),
                textcolor=(0.10, 0.10, 0.10),
                on_activate_call=lambda value=label: self.press(value),
            )

        bui.buttonwidget(
            parent=root,
            position=(28, 28),
            size=(252, 60),
            label="DEL",
            color=(0.34, 0.34, 0.32),
            textcolor=(1.0, 1.0, 1.0),
            on_activate_call=lambda: self.press("DEL"),
        )
        bui.buttonwidget(
            parent=root,
            position=(292, 28),
            size=(252, 60),
            label="=",
            color=(0.94, 0.93, 0.89),
            textcolor=(0.08, 0.08, 0.08),
            on_activate_call=self.calculate,
        )

    def _update_display(self):
        # Reduce text size for long expressions so digits never run outside.
        display_scale = max(0.62, min(1.15, 30.0 / max(30, len(self._expr))))
        bui.textwidget(edit=self._display, text=self._expr, scale=display_scale)

    def press(self, key):
        if key == "C":
            self._expr = "0"
            self._just_calculated = False
            self._last_expression = None
            self._last_result = None
        elif key == "DEL":
            if self._just_calculated:
                self._expr = "0"
            else:
                self._expr = self._expr[:-1] or "0"
            self._just_calculated = False
        else:
            operators = ("+", "−", "×", "÷")
            if self._just_calculated:
                if key in operators:
                    self._expr = self._last_result
                else:
                    self._expr = "0"
                self._just_calculated = False

            if key == ".":
                normalized = (self._expr.replace("−", "-")
                              .replace("×", "*").replace("÷", "/"))
                current = normalized
                for op in ("+", "-", "*", "/"):
                    current = current.replace(op, " ")
                current_number = current.split()[-1] if current.split() else ""
                if "." in current_number:
                    return

            if self._expr == "0" and key in "0123456789":
                self._expr = key
            elif self._expr == "0" and key == ".":
                self._expr = "0."
            else:
                self._expr += key
        self._update_display()

    def calculate(self):
        # A second consecutive tap on '=' publishes the result to party chat.
        if self._just_calculated and self._last_expression is not None:
            message = self._last_expression + " = " + self._last_result
            try:
                bs.chatmessage(message)
            except Exception as exc:
                bui.screenmessage(
                    "Could not send chat message: " + str(exc),
                    color=(1.0, 0.3, 0.3),
                )
            self._just_calculated = False
            return

        try:
            if len(self._expr) > 80:
                raise ValueError("Expression too long")
            normalized = (self._expr.replace("×", "*")
                          .replace("÷", "/").replace("−", "-"))
            result = _safe_eval(ast.parse(normalized, mode="eval"))
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            self._last_expression = self._expr
            self._last_result = str(result)
            self._expr = self._last_result
            self._just_calculated = True
        except Exception:
            self._expr = "Error"
            self._just_calculated = False
            self._last_expression = None
            self._last_result = None
        self._update_display()

    def show_info(self):
        # A separate overlay keeps the calculator underneath; closing it
        # returns directly to the calculator.
        if self._info_root is not None:
            return
        self._info_root = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(520, 290),
            scale=1.0,
            color=(0.12, 0.12, 0.12),
            transition="in_scale",
            stack_offset=(0, 0),
        )
        bui.textwidget(
            parent=self._info_root,
            position=(40, 218),
            size=(440, 42),
            text="راهنمای مود",
            color=(0.95, 0.94, 0.90),
            scale=1.2,
            h_align="center",
            v_align="center",
        )
        # Keep Persian and the English brand name in separate widgets.
        # This avoids the game's mixed right-to-left/left-to-right reordering.
        text_color = (0.82, 1.0, 0.72)
        bui.textwidget(
            parent=self._info_root,
            position=(40, 105),
            size=(230, 48),
            text="بهرام ساخته شده است با تشکر.",
            color=text_color,
            scale=0.82,
            h_align="center",
            v_align="center",
        )
        bui.textwidget(
            parent=self._info_root,
            position=(270, 105),
            size=(65, 48),
            text="Themx",
            color=text_color,
            scale=0.82,
            h_align="center",
            v_align="center",
        )
        bui.textwidget(
            parent=self._info_root,
            position=(335, 105),
            size=(145, 48),
            text="این مود توسط",
            color=text_color,
            scale=0.82,
            h_align="center",
            v_align="center",
        )
        bui.buttonwidget(
            parent=self._info_root,
            position=(472, 222),
            size=(40, 38),
            label="X",
            color=(0.28, 0.28, 0.27),
            textcolor=(0.95, 0.94, 0.90),
            on_activate_call=self.close_info,
        )

    def close_info(self):
        if self._info_root is not None:
            bui.containerwidget(edit=self._info_root, transition="out_scale")
            self._info_root = None

    def close(self):
        self.close_info()
        bui.containerwidget(edit=self._root_widget, transition="out_scale")


def _open_calculator():
    global _calculator_window
    try:
        _calculator_window = ThemxCalculatorWindow()
    except Exception as exc:
        bui.screenmessage(
            "Themx UI error: " + str(exc),
            color=(1.0, 0.25, 0.25),
        )


def _add_party_button(window):
    """Add a Themx launcher after the stock PartyWindow is constructed."""
    root = getattr(window, "_root_widget", None)
    if root is None or getattr(window, "_themx_button_added", False):
        return
    window._themx_button_added = True
    width = getattr(window, "_width", 500)
    height = getattr(window, "_height", 480)
    bui.buttonwidget(
        parent=root,
        position=(width - 145, height - 52),
        size=(95, 34),
        label="Themx",
        color=(0.82, 0.81, 0.77),
        textcolor=(0.10, 0.10, 0.10),
        on_activate_call=_open_calculator,
    )


# ba_meta export plugin
class Themx(babase.Plugin):
    """Themx plugin entry point."""

    def __init__(self):
        global _original_party_init
        if getattr(party.PartyWindow, "_themx_patched", False):
            return
        _original_party_init = party.PartyWindow.__init__

        def patched_init(window, *args, **kwargs):
            _original_party_init(window, *args, **kwargs)
            _add_party_button(window)

        party.PartyWindow.__init__ = patched_init
        party.PartyWindow._themx_patched = True
        bui.screenmessage(
            "Themx loaded. Open Party/Chat to see its button.",
            color=(0.85, 0.85, 0.80),
        )

    def get_name(self):
        return "Themx"
