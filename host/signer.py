import argparse
import os
from pathlib import Path
from . import crypto, firmware_verify

def write_secret(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)

def main():
    p = argparse.ArgumentParser(description="Offline ML-DSA firmware publisher")
    sub = p.add_subparsers(dest="command", required=True)
    k = sub.add_parser("keygen"); k.add_argument("directory", type=Path)
    s = sub.add_parser("sign")
    s.add_argument("image", type=Path); s.add_argument("keys", type=Path)
    s.add_argument("--target", default="esp32"); s.add_argument("--version", type=int, required=True)
    a = p.parse_args()
    if a.command == "keygen":
        a.directory.mkdir(parents=True, exist_ok=True)
        pk, sk = crypto.keypair("dsa")
        write_secret(a.directory/"secret.key", sk)
        with (a.directory/"public.key").open("xb") as f: f.write(pk)
    else:
        manifest, signature = firmware_verify.create(a.image, a.target, a.version,
            (a.keys/"public.key").read_bytes(), (a.keys/"secret.key").read_bytes())
        with Path(str(a.image)+".manifest").open("xb") as f: f.write(manifest)
        with Path(str(a.image)+".sig").open("xb") as f: f.write(signature)

if __name__ == "__main__": main()
