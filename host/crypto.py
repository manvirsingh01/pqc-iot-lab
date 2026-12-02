"""Strict Python bindings to the same portable C crypto used by firmware."""
import ctypes as c
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
lib = c.CDLL(str(ROOT / "build/libpqc.so"))
for name, args in {
    "pqc_kem_keypair": [c.c_void_p]*2,
    "pqc_kem_enc": [c.c_void_p]*3,
    "pqc_kem_dec": [c.c_void_p]*3,
    "pqc_dsa_keypair": [c.c_void_p]*2,
    "pqc_sign": [c.c_void_p, c.c_void_p, c.c_size_t, c.c_void_p],
    "pqc_verify": [c.c_void_p, c.c_void_p, c.c_size_t, c.c_void_p],
}.items():
    getattr(lib, name).argtypes = args
    getattr(lib, name).restype = c.c_int

def checked(rc):
    if rc != 0:
        raise ValueError("cryptographic operation rejected (code %d)" % rc)

def sized(data, size):
    if not isinstance(data, bytes) or len(data) != size:
        raise ValueError("expected %d bytes" % size)
    return data

def keypair(kind="kem"):
    if kind not in ("kem", "dsa"):
        raise ValueError("unknown algorithm")
    pk, sk = (800, 1632) if kind == "kem" else (1312, 2560)
    p, s = c.create_string_buffer(pk), c.create_string_buffer(sk)
    checked(getattr(lib, "pqc_%s_keypair" % kind)(p, s))
    return p.raw, s.raw

def encapsulate(pk):
    ct, ss = c.create_string_buffer(768), c.create_string_buffer(32)
    checked(lib.pqc_kem_enc(ct, ss, sized(pk, 800)))
    return ct.raw, ss.raw

def decapsulate(ct, sk):
    ss = c.create_string_buffer(32)
    checked(lib.pqc_kem_dec(ss, sized(ct, 768), sized(sk, 1632)))
    return ss.raw

def sign(msg, sk):
    sig = c.create_string_buffer(2420)
    checked(lib.pqc_sign(sig, msg, len(msg), sized(sk, 2560)))
    return sig.raw

def verify(sig, msg, pk):
    checked(lib.pqc_verify(sized(sig, 2420), msg, len(msg), sized(pk, 1312)))
