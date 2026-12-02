"""Generate public-only verification fixtures. Run after building host crypto."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host import crypto, firmware_verify
import hashlib

def main():
    pk, sk = crypto.keypair("dsa")
    msg = b"PQC IoT firmware verification fixture v1"
    sig = crypto.sign(msg, sk)
    image = b"PQC IoT synthetic update image v1" * 16
    manifest = firmware_verify.MANIFEST.pack(b"PQF1", firmware_verify.target_bytes("esp32"),
        2, len(image), hashlib.sha256(image).digest(), hashlib.sha256(pk).digest())
    manifest_sig = crypto.sign(manifest, sk)
    out = ["/* Generated disposable public fixture; no signing secret is stored. */"]
    for name, value in (("fixture_pk", pk), ("fixture_msg", msg), ("fixture_sig", sig),
                        ("fixture_image", image), ("fixture_manifest", manifest),
                        ("fixture_manifest_sig", manifest_sig)):
        out.append("static const unsigned char %s[] = {\n%s\n};" % (name,
            "\n".join("  "+",".join("0x%02x" % b for b in value[i:i+16])+"," for i in range(0,len(value),16))))
    (Path(__file__).resolve().parents[1]/"firmware/main/fixture.h").write_text("\n".join(out)+"\n")

if __name__ == "__main__": main()
