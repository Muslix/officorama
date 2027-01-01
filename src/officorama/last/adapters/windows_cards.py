"""Größe des Kartenspeichers über DXGI, die Schnittstelle, die auch der Task-Manager benutzt.

`Win32_VideoController` taugt dafür nicht: Es hört bei 4 GB auf.
"""

import ctypes
from ctypes import wintypes

from officorama.last.domain.cards import Card

_FACTORY = (ctypes.c_ubyte * 16).from_buffer_copy(  # IDXGIFactory1
    bytes.fromhex("78ae0a77 6ff2 ba4d a829 253c83d1b387")
)
_SOFTWARE = 2
# Stelle in der Methodentabelle, gezählt über alle Schnittstellen, von denen geerbt wird.
_RELEASE = 2
_GET_DESCRIPTION = 10
_ENUM_ADAPTERS = 12


class Description(ctypes.Structure):
    """DXGI_ADAPTER_DESC1."""

    _fields_ = (
        ("name", wintypes.WCHAR * 128),
        ("vendor", wintypes.UINT),
        ("device", wintypes.UINT),
        ("subsystem", wintypes.UINT),
        ("revision", wintypes.UINT),
        ("dedicated_memory", ctypes.c_size_t),
        ("dedicated_system_memory", ctypes.c_size_t),
        ("shared_memory", ctypes.c_size_t),
        ("luid_low", wintypes.DWORD),
        ("luid_high", wintypes.LONG),
        ("flags", wintypes.UINT),
    )


def _call(target: ctypes.c_void_p, method: int, *arguments: ctypes.c_void_p | wintypes.UINT) -> int:
    """Ruft eine Methode eines COM-Objekts über seine Methodentabelle auf."""
    table = ctypes.cast(target, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(type(a) for a in arguments))
    return prototype(table[method] or 0)(target, *arguments)


def _address(target: ctypes.c_void_p | Description) -> ctypes.c_void_p:
    return ctypes.c_void_p(ctypes.addressof(target))


def descriptions() -> list[Description]:
    """Alle Karten samt der Nachbildung, die Windows selbst mitbringt."""
    factory = ctypes.c_void_p()
    create = ctypes.WinDLL("dxgi.dll").CreateDXGIFactory1
    if create(ctypes.byref(_FACTORY), ctypes.byref(factory)) != 0:
        return []
    found: list[Description] = []
    try:
        while True:
            adapter, card = ctypes.c_void_p(), Description()
            index = wintypes.UINT(len(found))
            if _call(factory, _ENUM_ADAPTERS, index, _address(adapter)) != 0:
                return found
            try:
                _call(adapter, _GET_DESCRIPTION, _address(card))
            finally:
                _call(adapter, _RELEASE)
            found.append(card)
    finally:
        _call(factory, _RELEASE)


def real_cards() -> list[Card]:
    """Ohne die Nachbildung. Dieselbe Karte kann mehrmals darin stehen, siehe `total_memory`."""
    return [
        Card(
            luid=(each.luid_high & 0xFFFFFFFF) << 32 | each.luid_low,
            name=each.name,
            memory=each.dedicated_memory,
        )
        for each in descriptions()
        if not each.flags & _SOFTWARE
    ]
