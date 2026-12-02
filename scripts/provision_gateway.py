"""Convert a provisioned gateway public key into the firmware trust anchor."""
import argparse
from pathlib import Path

def main():
    p=argparse.ArgumentParser(); p.add_argument("public_key",type=Path)
    a=p.parse_args(); key=a.public_key.read_bytes()
    if len(key)!=1312: p.error("expected ML-DSA-44 public key (1312 bytes)")
    out=Path(__file__).resolve().parents[1]/"firmware/main/gateway_key.h"
    out.write_text("/* Provisioned public trust anchor. */\nstatic const unsigned char gateway_public_key[1312]={"+
        ",".join(str(x) for x in key)+"};\n")
    print(out)

if __name__ == "__main__": main()
