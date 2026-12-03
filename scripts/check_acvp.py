"""Exercise selected pinned ACVP sample vectors using the host shared library."""
import ctypes as c
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from host.crypto import checked, decapsulate, lib


def check(group, test):
    data = lambda key: bytes.fromhex(test[key])
    group_info = group["group"]
    mode = group["mode"]
    kem = group["algorithm"] == "ML-KEM"
    prefix = "PQCP_MLKEM_NATIVE_MLKEM512_" if kem else "PQCP_MLDSA_NATIVE_MLDSA44_"
    if mode == "keyGen":
        pk = c.create_string_buffer(800 if kem else 1312)
        sk = c.create_string_buffer(1632 if kem else 2560)
        seed = data("d") + data("z") if kem else data("seed")
        function = getattr(lib, prefix + ("keypair_derand" if kem else "keypair_internal"))
        checked(function(pk, sk, seed))
        return (pk.raw, sk.raw) == (data("ek" if kem else "pk"), data("dk" if kem else "sk"))
    if mode == "encapDecap":
        if group_info["function"] == "decapsulation":
            return decapsulate(data("c"), data("dk")) == data("k")
        ciphertext, secret = c.create_string_buffer(768), c.create_string_buffer(32)
        checked(getattr(lib, prefix + "enc_derand")(ciphertext, secret, data("ek"), data("m")))
        return (ciphertext.raw, secret.raw) == (data("c"), data("k"))
    if group_info["signatureInterface"] != "external" or group_info["preHash"] != "pure":
        raise ValueError("unsupported signature mode")
    message, context = data("message"), data("context")
    if mode == "sigGen" and group_info["deterministic"]:
        signature = c.create_string_buffer(2420)
        pre = bytes([0, len(context)]) + context
        checked(getattr(lib, prefix + "signature_internal")(signature, message, c.c_size_t(len(message)),
                pre, c.c_size_t(len(pre)), bytes(32), data("sk"), 0))
        return signature.raw == data("signature")
    if mode == "sigVer":
        rc = getattr(lib, prefix + "verify")(data("signature"), message, c.c_size_t(len(message)),
                context, c.c_size_t(len(context)), data("pk"))
        return (rc == 0) == test["testPassed"]
    raise ValueError(mode)


if __name__ == "__main__":
    count = 0
    for group in json.loads((ROOT / "tests/vectors/acvp.json").read_text()):
        for test in group["tests"]:
            if not check(group, test):
                sys.exit(f"ACVP mismatch for {group['algorithm']} {group['mode']} tcId={test['tcId']}")
            count += 1
    print(f"{count} NIST ACVP sample cases passed")
