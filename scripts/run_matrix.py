"""Independent host-process repetitions, immutable JSONL and provenance."""
import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
import uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_storage import new_run, export_run

def worker(profile, run_id, boot):
    from host import crypto
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import hashes
    # Allocate keys/inputs outside measured intervals except explicit keygen.
    pk, sk = crypto.keypair(); ct, ss = crypto.encapsulate(pk)
    spk, ssk = crypto.keypair("dsa")
    classical = ec.generate_private_key(ec.SECP256R1())
    peer = ec.generate_private_key(ec.SECP256R1()).public_key()
    for i in range(-profile["warmup"], max(100, profile["repetitions"])):
        pk, sk = crypto.keypair(); ct, ss = crypto.encapsulate(pk)
        msg = ("benchmark-%s-%d" % (boot, i)).encode()
        sig = crypto.sign(msg, ssk)
        esig = classical.sign(msg, ec.ECDSA(hashes.SHA256()))
        operations = [
            ("ML-KEM", "512", "keygen", lambda: crypto.keypair()),
            ("ML-KEM", "512", "encapsulate", lambda: crypto.encapsulate(pk)),
            ("ML-KEM", "512", "decapsulate", lambda: crypto.decapsulate(ct, sk)),
            ("ML-DSA", "44", "keygen", lambda: crypto.keypair("dsa")),
            ("ML-DSA", "44", "sign", lambda: crypto.sign(msg, ssk)),
            ("ML-DSA", "44", "verify", lambda: crypto.verify(sig, msg, spk)),
            ("ECDH", "P-256", "keygen", lambda: ec.generate_private_key(ec.SECP256R1())),
            ("ECDH", "P-256", "exchange", lambda: classical.exchange(ec.ECDH(), peer)),
            ("ECDSA", "P-256", "sign", lambda: classical.sign(msg, ec.ECDSA(hashes.SHA256()))),
            ("ECDSA", "P-256", "verify", lambda: classical.public_key().verify(esig, msg, ec.ECDSA(hashes.SHA256()))),
        ]
        for algorithm, param, op, fn in operations:
            if i >= profile["repetitions"] and (algorithm, op) != ("ML-DSA", "sign"):
                continue
            status, error = "PASS", None
            start = time.perf_counter_ns()
            try: value = fn()
            except Exception as exc: status, error = "FAIL_CORRECTNESS", type(exc).__name__
            elapsed = (time.perf_counter_ns()-start)/1000
            if status == "PASS" and algorithm == "ML-KEM" and op == "decapsulate" and value != ss:
                status, error = "FAIL_CORRECTNESS", "shared_secret_mismatch"
            if status == "PASS" and (algorithm, op) == ("ML-DSA", "sign"):
                try:
                    crypto.verify(value, msg, spk)
                except ValueError:
                    status, error = "FAIL_CORRECTNESS", "generated_signature"
            if i < 0 and status == "PASS": continue
            record = dict(run_id=run_id, boot_id=boot, iteration=i,
                stage="A", measurement_source="host", algorithm=algorithm, parameter_set=param,
                operation=op, status=status, error_code=error, elapsed_us=elapsed,
                cycles=None, heap_min_free_bytes=None, stack_observed_bytes=None,
                tx_bytes=None, rx_bytes=None, energy_uj=None, energy_source=None,
                sensor_deadline_misses=None, reset_reason=None)
            print(json.dumps(record), flush=True)
            if status != "PASS":
                raise SystemExit("Host correctness check failed")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--worker", action="store_true")
    p.add_argument("--run-id"); p.add_argument("--boot-id")
    a=p.parse_args(); profile=json.loads(a.profile.read_text())
    if profile["measurement_source"] != "host": p.error("this runner measures host only")
    for key in ("repetitions", "boots", "warmup"):
        if type(profile[key]) is not int or profile[key] < 1:
            p.error("invalid "+key)
    if a.worker: return worker(profile,a.run_id,a.boot_id)
    run_id=uuid.uuid4().hex
    manifest=dict(run_id=run_id, profile=profile,
        os=platform.platform(), machine=platform.machine(), python=sys.version,
        rng="OS /dev/urandom", backend="portable C -O2",
        crypto_library_sha256=hashlib.sha256((ROOT/"build/libpqc.so").read_bytes()).hexdigest(),
        dependencies=json.loads((ROOT/"dependencies.lock").read_text()),
        timing_scope="Python binding and operation, excludes logging; classical uses cryptography/OpenSSL",
        boots_semantics="independent host processes, not physical boots")
    files=[ROOT/"Makefile",ROOT/"requirements.txt"]
    for directory in ("shared","host","scripts","experiments"):
        files.extend(p for p in (ROOT/directory).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    manifest["source_files_sha256"]={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    output = new_run("host", "host", "pilot", **manifest)
    try:
        with (output / "records.jsonl").open("x") as records:
            for boot in range(profile["boots"]):
                subprocess.run([sys.executable, __file__, "--profile", str(a.profile.resolve()),
                    "--worker", "--run-id", run_id, "--boot-id", str(boot)], stdout=records, check=True)
    finally:
        export_run(output)
    print(output)

if __name__ == "__main__": main()
