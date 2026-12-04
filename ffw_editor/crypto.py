"""
FarFarWest save crypto layer.

Key derivation (unchanged across versions):
    key  = SHA-256(seed)
    seed = <SteamID> + <party-member-names-concatenated>   (UTF-8)

Two on-disk container formats exist:

Legacy (v1, saves up to ~Oct 2026):
    bytes[0..16)   = IV
    bytes[16..end) = AES-256-CBC( GVAS + zero padding to 16 )

Current (v2, game update ~Nov 2026):
    bytes[0..16)      = IV
    bytes[16..end-4)  = AES-256-CBC( GVAS + footer + PKCS7 padding )
    bytes[end-4..end) = tail  b"FK" + u16 tag   (seen: 46 4B C3 0A)

    footer (16 bytes, little-endian):
        b"FFWT" | u16 version (2) | u16 tag (0x0AC3) | u32 len(GVAS) | u32 CRC32(GVAS)

decrypt() auto-detects the format and returns only the GVAS bytes.
Use unpack()/pack() when you need to write back in the same format.
"""
from __future__ import annotations

import hashlib
import os
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from Crypto.Cipher import AES


FOOTER_MAGIC = b"FFWT"
FOOTER_FMT = "<4sHHII"
FOOTER_SIZE = struct.calcsize(FOOTER_FMT)  # 16
TAIL_MAGIC = b"FK"


@dataclass(frozen=True)
class SaveFormat:
    container: int            # 1 = legacy, 2 = FFWT footer + FK tail
    footer_version: int = 2
    footer_tag: int = 0x0AC3
    tail: bytes = b"FK\xc3\x0a"


LEGACY = SaveFormat(container=1)
CURRENT = SaveFormat(container=2)


def derive_key(seed: str | bytes) -> bytes:
    if isinstance(seed, str):
        seed = seed.encode("utf-8")
    return hashlib.sha256(seed).digest()


def _aes_decrypt(blob: bytes, key: bytes) -> bytes:
    if len(blob) < 32 or len(blob) % 16 != 0:
        raise ValueError(f"bad encrypted size {len(blob)}")
    return AES.new(key, AES.MODE_CBC, iv=blob[:16]).decrypt(blob[16:])


def unpack(data: bytes, key: bytes) -> tuple[bytes, SaveFormat]:
    """Decrypt a save file. Returns (gvas_bytes, detected_format)."""
    # v2: 4-byte "FK.." tail after the ciphertext
    if len(data) % 16 == 4 and data[-4:-2] == TAIL_MAGIC:
        tail = data[-4:]
        pt = _aes_decrypt(data[:-4], key)
        if pt[:4] != b"GVAS":
            raise ValueError("wrong key (decrypt produced non-GVAS data) - "
                             "is the file name still <SteamID>.save?")
        pad = pt[-1]
        if not 1 <= pad <= 16 or pt[-pad:] != bytes([pad]) * pad:
            raise ValueError("bad PKCS7 padding in save")
        pt = pt[:-pad]
        magic, ver, tag, length, crc = struct.unpack(FOOTER_FMT, pt[-FOOTER_SIZE:])
        if magic != FOOTER_MAGIC:
            raise ValueError(f"missing FFWT footer (got {magic!r})")
        gvas = pt[:-FOOTER_SIZE]
        if length != len(gvas):
            raise ValueError(f"footer length {length} != GVAS length {len(gvas)}")
        if crc != zlib.crc32(gvas):
            raise ValueError("footer CRC32 mismatch - save is corrupt")
        return gvas, SaveFormat(container=2, footer_version=ver, footer_tag=tag, tail=tail)

    # v1 legacy
    pt = _aes_decrypt(data, key)
    if pt[:4] != b"GVAS":
        raise ValueError(f"decrypt produced non-GVAS magic: {pt[:8].hex()}")
    return pt, LEGACY


def pack(gvas: bytes, key: bytes, fmt: SaveFormat = CURRENT,
         iv: bytes | None = None) -> bytes:
    """Encrypt GVAS bytes into a save file in the given container format."""
    if gvas[:4] != b"GVAS":
        raise ValueError("plaintext must start with GVAS")
    if iv is None:
        iv = os.urandom(16)
    if len(iv) != 16:
        raise ValueError("iv must be 16 bytes")

    if fmt.container == 1:
        pt = gvas
        if len(pt) % 16:
            pt += b"\x00" * (16 - len(pt) % 16)
        return iv + AES.new(key, AES.MODE_CBC, iv=iv).encrypt(pt)

    footer = struct.pack(FOOTER_FMT, FOOTER_MAGIC, fmt.footer_version,
                         fmt.footer_tag, len(gvas), zlib.crc32(gvas))
    pt = gvas + footer
    pad = 16 - len(pt) % 16
    pt += bytes([pad]) * pad
    return iv + AES.new(key, AES.MODE_CBC, iv=iv).encrypt(pt) + fmt.tail


# ---- backwards-compatible helpers --------------------------------------
def decrypt(data: bytes, key: bytes) -> bytes:
    return unpack(data, key)[0]


def encrypt(plaintext: bytes, key: bytes, iv: bytes | None = None,
            fmt: SaveFormat = CURRENT) -> bytes:
    return pack(plaintext, key, fmt, iv)


def decrypt_file(path: str | Path, key: bytes) -> bytes:
    return decrypt(Path(path).read_bytes(), key)


def encrypt_file(plaintext: bytes, path: str | Path, key: bytes,
                 fmt: SaveFormat = CURRENT) -> None:
    Path(path).write_bytes(encrypt(plaintext, key, fmt=fmt))
