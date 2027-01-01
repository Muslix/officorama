"""Tokens in der Windows-Anmeldeinformationsverwaltung. Nur sie verschlüsselt und speichert sie."""

import ctypes
from ctypes import wintypes
from functools import cache
from typing import ClassVar

from officorama.git.application.renamed_keyring import RenamedKeyring
from officorama.git.domain.refusals import KeyringError
from officorama.git.ports.forge import Keyring
from officorama.shared.language import sentence

_GENERIC = 1
_LOCAL_MACHINE = 2
"""Bleibt auf diesem PC und wandert nicht mit dem Konto auf andere."""
_NOT_FOUND = 1168


class _Credential(ctypes.Structure):
    _fields_: ClassVar = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.c_void_p),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


@cache
def _vault() -> ctypes.WinDLL:
    vault = ctypes.WinDLL("advapi32", use_last_error=True)
    named = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD)
    vault.CredReadW.argtypes = (*named, ctypes.c_void_p)
    vault.CredReadW.restype = wintypes.BOOL
    vault.CredWriteW.argtypes = (ctypes.POINTER(_Credential), wintypes.DWORD)
    vault.CredWriteW.restype = wintypes.BOOL
    vault.CredDeleteW.argtypes = named
    vault.CredDeleteW.restype = wintypes.BOOL
    vault.CredFree.argtypes = (ctypes.c_void_p,)
    vault.CredFree.restype = None
    return vault


class WindowsKeyring(Keyring):
    def __init__(self, prefix: str) -> None:
        self._prefix = prefix

    def read(self, server: str) -> str | None:
        found = ctypes.POINTER(_Credential)()
        if not _vault().CredReadW(self._target(server), _GENERIC, 0, ctypes.byref(found)):
            if ctypes.get_last_error() == _NOT_FOUND:
                return None
            raise _refused()
        try:
            kept = found.contents
            return ctypes.string_at(kept.CredentialBlob, kept.CredentialBlobSize).decode()
        except ValueError:  # Das hat jemand anders dort abgelegt.
            raise KeyringError(sentence("forge.keyring", code="–")) from None
        finally:
            _vault().CredFree(found)

    def keep(self, server: str, token: str) -> None:
        secret = token.encode()
        kept = _Credential(
            Type=_GENERIC,
            TargetName=self._target(server),
            CredentialBlobSize=len(secret),
            CredentialBlob=ctypes.cast(ctypes.create_string_buffer(secret), ctypes.c_void_p),
            Persist=_LOCAL_MACHINE,
            UserName=self._prefix,
        )
        if not _vault().CredWriteW(ctypes.byref(kept), 0):
            raise _refused()

    def forget(self, server: str) -> None:
        deleted = _vault().CredDeleteW(self._target(server), _GENERIC, 0)
        if not deleted and ctypes.get_last_error() != _NOT_FOUND:
            raise _refused()

    def _target(self, server: str) -> str:
        return f"{self._prefix}:{server}"


def windows_keyring(name: str = "Officorama", before: str = "Teambuero") -> Keyring:
    return RenamedKeyring(WindowsKeyring(name), WindowsKeyring(before))


def _refused() -> KeyringError:
    return KeyringError(sentence("forge.keyring", code=str(ctypes.get_last_error())))
