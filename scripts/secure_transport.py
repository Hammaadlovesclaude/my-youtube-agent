"""Authenticated encryption for an isolated single-purpose upload relay. No credentials here."""
import hashlib
import json
import os
import secrets
import struct
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"TFUP1"
MAX_MEDIA = 180 * 1024 * 1024
MAX_META = 10000

def encrypt(data: bytes, key: bytes, aad: str) -> bytes:
    if len(key) != 32:
        raise ValueError("invalid transfer key")
    nonce = secrets.token_bytes(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, aad.encode("ascii"))

def decrypt(blob: bytes, key: bytes, aad: str) -> bytes:
    if len(key) != 32 or not blob.startswith(MAGIC) or len(blob) > MAX_MEDIA + MAX_META + 4096:
        raise ValueError("invalid encrypted transfer")
    nonce = blob[len(MAGIC):len(MAGIC) + 12]
    return AESGCM(key).decrypt(nonce, blob[len(MAGIC) + 12:], aad.encode("ascii"))

def payload(meta: dict, video: bytes) -> bytes:
    m = json.dumps(meta, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if not 0 < len(m) <= MAX_META or not 1024 <= len(video) <= MAX_MEDIA:
        raise ValueError("invalid payload size")
    return struct.pack(">L", len(m)) + m + video

def unpack(raw: bytes):
    if len(raw) < 5:
        raise ValueError("invalid payload")
    n, = struct.unpack(">L", raw[:4])
    if not 0 < n <= MAX_META or len(raw) <= 4 + n:
        raise ValueError("invalid metadata length")
    m = json.loads(raw[4:4 + n])
    v = raw[4 + n:]
    if len(v) > MAX_MEDIA or m.get("sha256") != hashlib.sha256(v).hexdigest():
        raise ValueError("media integrity check failed")
    return m, v
