"""Scorciatoia globale di Windows. Qt non la offre: serve RegisterHotKey.

Altrove SUPPORTED è falso: la si assegna nelle impostazioni del sistema al comando con --palette,
che funziona anche con Wayland, dove un programma non può ascoltare la tastiera degli altri.
"""

from __future__ import annotations

import ctypes
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence

from devhub.system import WINDOWS

SUPPORTED = WINDOWS

ALT, CTRL, SHIFT, WIN, NO_REPEAT = 1, 2, 4, 8, 0x4000
SPACE = 0x20
WM_QUIT, WM_HOTKEY = 0x0012, 0x0312

# tasti senza un carattere proprio: codice virtuale di Windows
KEYS = {
    Qt.Key.Key_Space: SPACE, Qt.Key.Key_Return: 0x0D, Qt.Key.Key_Enter: 0x0D,
    Qt.Key.Key_Backspace: 0x08, Qt.Key.Key_Delete: 0x2E, Qt.Key.Key_Insert: 0x2D,
    Qt.Key.Key_Home: 0x24, Qt.Key.Key_End: 0x23, Qt.Key.Key_PageUp: 0x21,
    Qt.Key.Key_PageDown: 0x22, Qt.Key.Key_Left: 0x25, Qt.Key.Key_Up: 0x26,
    Qt.Key.Key_Right: 0x27, Qt.Key.Key_Down: 0x28,
}

if SUPPORTED:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.PostThreadMessageW.argtypes = [
        wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
    user32.VkKeyScanW.restype = ctypes.c_short


def native(key: str) -> tuple[int, int]:
    """Modificatori e codice virtuale di "Alt+D"; codice 0 se il tasto non è previsto."""
    sequence = QKeySequence(key)
    if not SUPPORTED or sequence.count() != 1:
        return 0, 0
    held, code = sequence[0].keyboardModifiers(), sequence[0].key()
    modifiers = sum(
        value for flag, value in (
            (Qt.KeyboardModifier.AltModifier, ALT), (Qt.KeyboardModifier.ControlModifier, CTRL),
            (Qt.KeyboardModifier.ShiftModifier, SHIFT), (Qt.KeyboardModifier.MetaModifier, WIN),
        ) if held & flag
    )
    if Qt.Key.Key_F1 <= code <= Qt.Key.Key_F24:
        return modifiers, 0x70 + code - Qt.Key.Key_F1
    if code in KEYS:
        return modifiers, KEYS[code]
    if not 0x20 < code <= 0xFFFF:
        return modifiers, 0
    found = user32.VkKeyScanW(chr(code).lower())  # dipende dalla tastiera in uso
    return modifiers, 0 if found == -1 else found & 0xFF


def types_a_character(key: str) -> bool:
    """Vero se con AltGr (Ctrl+Alt) quel tasto scrive un simbolo, come @ o €."""
    modifiers, code = native(key)
    if modifiers & (CTRL | ALT) != CTRL | ALT or not code:
        return False
    for symbol in "@€[]{}#~\\|":
        found = user32.VkKeyScanW(symbol)
        if found != -1 and found & 0xFF == code and (found >> 8) & 6 == 6:
            return bool(found >> 8 & 1) == bool(modifiers & SHIFT)
    return False


class Hotkey(QThread):
    """Thread con la propria coda messaggi: funziona anche durante menu e trascinamenti."""

    pressed = Signal()

    def __init__(self, modifiers: int, key: int = SPACE, parent=None):
        super().__init__(parent)
        self.modifiers, self.key = modifiers, key
        self.thread_id = 0
        self.registered = False
        self._ready = threading.Event()

    def run(self) -> None:
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        # Crea la coda messaggi, senza la quale stop() non potrebbe scrivere al thread.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        self.registered = bool(
            user32.RegisterHotKey(None, 1, self.modifiers | NO_REPEAT, self.key))
        self._ready.set()
        if not self.registered:
            return
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self.pressed.emit()
        user32.UnregisterHotKey(None, 1)

    def activate(self) -> bool:
        """Avvia l'ascolto. False se un altro programma usa già la combinazione."""
        self.start()
        self._ready.wait(5)
        return self.registered

    def stop(self) -> None:
        if self.isRunning():
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self.wait()
