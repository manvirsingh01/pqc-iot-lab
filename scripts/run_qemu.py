"""Run the compiled ESP32 self-test firmware in Espressif QEMU, retain evidence.

Activate ESP-IDF first; this script uses its esptool installation.
"""
import argparse
import hashlib
import json
import os
import selectors
import subprocess
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
from scripts.run_storage import new_run, export_run

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--qemu",type=Path,required=True)
    p.add_argument("--timeout",type=int,default=120)
    p.add_argument("--build-dir",type=Path,default=ROOT/"firmware/build")
    a=p.parse_args()
    build=a.build_dir.resolve()
    config = json.loads((build / "config/sdkconfig.json").read_text())
    if not config.get("PQC_SIMULATION"):
        p.error("Select a firmware build configured with PQC_SIMULATION")
    profile = "full" if config.get("PQC_FULL_ROLE") else "network" if config.get("PQC_NETWORK") else "offline"
    output = new_run("sim", "esp32", profile)
    flash=output/"flash.bin"
    subprocess.run([sys.executable,"-m","esptool","--chip","esp32","merge_bin",
        "-o",str(flash),"--fill-flash-size","2MB","@flash_args"],cwd=build,check=True)
    binary=a.qemu.resolve()
    manifest=dict(**json.loads((output/"manifest.json").read_text()),simulator="Espressif QEMU",
        simulator_version=subprocess.check_output([str(binary),"--version"],text=True).splitlines()[0],
        firmware_sha256=hashlib.sha256((build/"pqc_iot.bin").read_bytes()).hexdigest(),
        dependencies=json.loads((ROOT/"dependencies.lock").read_text()))
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    command=[str(binary),"-nographic","-machine","esp32","-drive",
        "file=%s,if=mtd,format=raw"%flash,"-no-reboot"]
    proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    deadline=time.monotonic()+a.timeout; pending=b""; images=0; operations=0; failed=False
    staged=False; complete=False
    selector=selectors.DefaultSelector(); selector.register(proc.stdout,selectors.EVENT_READ)
    try:
        with (output/"serial.log").open("xb") as raw,(output/"records.jsonl").open("x") as records:
            while time.monotonic()<deadline and not complete:
                if not selector.select(timeout=1):
                    if proc.poll() is not None: break
                    continue
                chunk=os.read(proc.stdout.fileno(),65536)
                if not chunk: break
                raw.write(chunk); raw.flush(); pending+=chunk
                while b"\n" in pending:
                    line,pending=pending.split(b"\n",1)
                    try: record=json.loads(line)
                    except (ValueError,UnicodeError): continue
                    records.write(json.dumps(record)+"\n"); records.flush()
                    if record.get("event") == "build": staged = record.get("methodology_version") == 1
                    if "operation" in record and "elapsed_us" in record: operations+=1
                    if record.get("event")=="firmware_validation": images+=1
                    complete = record.get("event") == "benchmark_complete" if staged else images >= 2
                    if record.get("status", "PASS")!="PASS": failed=True
    finally:
        selector.close(); proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        proc.stdout.close()
        export_run(output)
    print(output)
    if failed or not complete or images<2 or operations==0:
        raise SystemExit("Simulation incomplete or failed; inspect retained serial.log")
    print("ESP32 simulation passed: %d timed records, %d firmware validation decisions"%(operations, images))

if __name__ == "__main__": main()
