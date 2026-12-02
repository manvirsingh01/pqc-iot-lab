"""Fixed binary signed manifest, suitable for bounded embedded parsing."""
import hashlib
import struct
from pathlib import Path
from . import crypto

# Magic/version, 32-byte NUL-padded UTF-8 target, monotonic uint64 version,
# uint64 length, SHA-256 image digest, SHA-256 signer key ID.
MANIFEST = struct.Struct("!4s32sQQ32s32s")

def digest_file(path):
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.digest()

def target_bytes(target):
    raw = target.encode("utf-8")
    if not 1 <= len(raw) <= 31 or b"\x00" in raw:
        raise ValueError("invalid target")
    return raw.ljust(32, b"\x00")

def create(image, target, version, pk, sk):
    if not 0 < version < 2**64:
        raise ValueError("version must be a positive uint64")
    size, digest = digest_file(image)
    manifest = MANIFEST.pack(b"PQF1", target_bytes(target), version, size,
                             digest, hashlib.sha256(pk).digest())
    return manifest, crypto.sign(manifest, sk)

def verify(image, manifest, signature, pk, target, current_version):
    if len(manifest) != MANIFEST.size:
        raise ValueError("manifest bounds")
    magic, board, version, size, digest, signer = MANIFEST.unpack(manifest)
    if magic != b"PQF1" or board != target_bytes(target) or version <= current_version:
        raise ValueError("target or rollback policy rejected")
    if signer != hashlib.sha256(pk).digest():
        raise ValueError("untrusted signer")
    crypto.verify(signature, manifest, pk)
    if digest_file(image) != (size, digest):
        raise ValueError("image length or digest mismatch")
    return version
