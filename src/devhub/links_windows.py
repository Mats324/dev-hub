"""File .lnk di Windows, scritti e letti con le interfacce COM della shell.

Portano lo stesso AppUserModelID della finestra: così Windows riconosce DEV HUB anche quando lo
si aggiunge alla barra delle applicazioni dal menu Start.
"""

from __future__ import annotations

import ctypes
from ctypes import POINTER, WINFUNCTYPE, byref, c_int, c_ulong, c_ushort, c_void_p, c_wchar_p
from pathlib import Path

from devhub.i18n import tr

APP_ID = "DevHub.DevHub"
_GUID = ctypes.c_byte * 16


def _guid(text: str) -> _GUID:
    import uuid
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


CLSID_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
IID_SHELL_LINK = "000214F9-0000-0000-C000-000000000046"
IID_PERSIST_FILE = "0000010b-0000-0000-C000-000000000046"
IID_PROPERTY_STORE = "886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"
APP_ID_KEY = ("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3", 5)  # PKEY_AppUserModel_ID
VT_LPWSTR = 31


class _PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", c_ulong)]


class _PropVariant(ctypes.Structure):
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                ("value", c_void_p), ("extra", c_void_p)]


def _call(pointer: c_void_p, index: int, *args, types=()):
    table = ctypes.cast(pointer, POINTER(POINTER(c_void_p))).contents
    function = WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(table[index])
    return function(pointer, *args)


def _query(pointer: c_void_p, iid: str) -> c_void_p:
    result = c_void_p()
    _call(pointer, 0, byref(_guid(iid)), byref(result), types=(c_void_p, c_void_p))
    return result


def _release(*pointers: c_void_p) -> None:
    for pointer in pointers:
        if pointer:
            _call(pointer, 2)


def _shell_link() -> c_void_p:
    ole = ctypes.windll.ole32
    ole.CoInitializeEx(None, 2)  # già attivo con Qt: il risultato non conta
    link = c_void_p()
    ole.CoCreateInstance(byref(_guid(CLSID_SHELL_LINK)), None, 1,
                         byref(_guid(IID_SHELL_LINK)), byref(link))
    if not link:
        raise OSError(tr("Windows non permette di creare il collegamento."))
    return link


def create(destination: Path, target: tuple[str, str, str], icon: Path) -> Path:
    """Crea o aggiorna il collegamento. Solleva OSError se Windows rifiuta."""
    program, arguments, workdir = target
    link = _shell_link()
    store = persist = None
    try:
        _call(link, 20, program, types=(c_wchar_p,))  # SetPath
        _call(link, 11, arguments, types=(c_wchar_p,))  # SetArguments
        _call(link, 9, workdir, types=(c_wchar_p,))  # SetWorkingDirectory
        _call(link, 7, tr("Catalogo e avvio dei progetti"), types=(c_wchar_p,))  # SetDescription
        _call(link, 17, str(icon), 0, types=(c_wchar_p, c_int))  # SetIconLocation
        store = _query(link, IID_PROPERTY_STORE)
        key = _PropertyKey(_guid(APP_ID_KEY[0]), APP_ID_KEY[1])
        text = ctypes.create_unicode_buffer(APP_ID)
        value = _PropVariant(VT_LPWSTR, 0, 0, 0, ctypes.cast(text, c_void_p))
        _call(store, 6, byref(key), byref(value), types=(c_void_p, c_void_p))  # SetValue
        _call(store, 7)  # Commit
        persist = _query(link, IID_PERSIST_FILE)
        result = _call(persist, 6, str(destination), 1, types=(c_wchar_p, c_int))  # Save
    except OSError as exc:
        raise OSError(tr("Collegamento non creato: {0}", exc.strerror or exc)) from None
    finally:
        _release(persist, store, link)
    if result != 0 or not destination.is_file():
        raise OSError(tr("Collegamento non creato in {0}.", destination.parent))
    return destination


def read(file: Path) -> dict[str, str]:
    """Programma, argomenti, cartella e identità salvati nel collegamento."""
    link = _shell_link()
    persist = store = None
    try:
        persist = _query(link, IID_PERSIST_FILE)
        _call(persist, 5, str(file), 0, types=(c_wchar_p, c_ulong))  # Load
        buffer = ctypes.create_unicode_buffer(1024)
        _call(link, 3, buffer, 1024, None, 0, types=(c_wchar_p, c_int, c_void_p, c_ulong))
        program = buffer.value
        _call(link, 10, buffer, 1024, types=(c_wchar_p, c_int))  # GetArguments
        arguments = buffer.value
        _call(link, 8, buffer, 1024, types=(c_wchar_p, c_int))  # GetWorkingDirectory
        workdir = buffer.value
        store = _query(link, IID_PROPERTY_STORE)
        key = _PropertyKey(_guid(APP_ID_KEY[0]), APP_ID_KEY[1])
        value = _PropVariant()
        _call(store, 5, byref(key), byref(value), types=(c_void_p, c_void_p))  # GetValue
        app_id = ctypes.wstring_at(value.value) if value.vt == VT_LPWSTR and value.value else ""
        ctypes.windll.ole32.PropVariantClear(byref(value))
    finally:
        _release(store, persist, link)
    return {"program": program, "arguments": arguments, "workdir": workdir, "app_id": app_id}
