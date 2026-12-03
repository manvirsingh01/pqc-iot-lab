"""Capture a fresh ESP32 benchmark boot and export its structured evidence."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_storage import new_run, export_run

import serial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action")
    parser.add_argument("device")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--power-cycle", action="store_true", help="Wait for an operator-performed physical power cycle")
    args = parser.parse_args()
    action, device = args.action, args.device
    metadata = {"operator_power_cycle": args.power_cycle}
    plan = None
    if args.plan:
        from scripts.campaign_method import read_plan
        plan = read_plan(args.plan)
        if not args.power_cycle or action != "check-full":
            parser.error("Wireless campaign capture requires check-full and --power-cycle")
        metadata["plan_sha256"] = hashlib.sha256(args.plan.read_bytes()).hexdigest()
        metadata["plan"] = plan
    classical = action == 'bench-classical'
    required = {'keygen', 'sign', 'verify'} if classical else {
        'keygen', 'encapsulate', 'decapsulate', 'verify', 'verify_tampered'}
    full = action == 'check-full'
    if full:
        required.update({'dsa_keygen', 'dsa_sign'})
    gateway_ok = False
    with serial.Serial(device, 115200, timeout=1) as port:
        directory = new_run('hw', 'esp32', 'classical' if classical else 'full' if full else 'offline', action=action, **metadata)
        print(f'Capturing in {directory}. If the board does not restart, press EN.', flush=True)
        counts = set()
        images = set()
        run = None
        sign_repetitions = 0
        repetitions = 0
        finished = False
        deadline = time.monotonic() + 600
        staged = False
        try:
            with (directory / 'serial.log').open('wb') as raw, (directory / 'records.jsonl').open('w') as records:
                if args.power_cycle:
                    print("Cycle the target supply now. Keep the serial adapter powered.", flush=True)
                    port.reset_input_buffer()
                else:
                    port.dtr = False
                    port.rts = True
                    time.sleep(.1)
                    port.reset_input_buffer()
                    port.rts = False
                while time.monotonic() < deadline:
                    line = port.readline()
                    raw.write(line)
                    try:
                        r = json.loads(line)
                    except (ValueError, UnicodeError):
                        continue
                    if not isinstance(r, dict):
                        continue
                    event = r.get('event')
                    if event == 'boot':
                        if run:
                            raise SystemExit('Board restarted before completion.')
                        run = r.get('run_id')
                        if (r.get('profile') == 'classical') != classical:
                            raise SystemExit('Unexpected firmware profile. Select the matching install command.')
                    if not run:
                        continue
                    if r.get('run_id', run) != run:
                        raise SystemExit('Unexpected run identifier.')
                    r.setdefault('run_id', run)
                    records.write(json.dumps(r) + '\n')
                    deadline = time.monotonic() + 600
                    if event == 'build':
                        staged = r.get("methodology_version") == 1
                        if plan and (not staged or r["elf_sha256"] != plan["elf_sha256"] or
                                     r["warmup"] != plan["warmup"] or r["repetitions"] != plan["repetitions"]):
                            raise SystemExit("Build disagrees with frozen campaign plan")
                    if event == 'signing_plan':
                        sign_repetitions = r['sign_repetitions']
                    if 'repetitions' in r:
                        repetitions = r['repetitions']
                    if r.get('status', 'PASS') != 'PASS' and r.get('stage') != 'E':
                        raise SystemExit(f'Board reported failure: {r}')
                    if 'elapsed_us' in r and r.get('iteration', 0) >= 0:
                        if r.get('measurement_source') != 'hardware':
                            raise SystemExit('Firmware must use the physical hardware profile.')
                        counts.add((r.get('stage'), r['iteration'], r['operation']))
                    if event == 'firmware_validation' and r['accepted'] != r['tampered']:
                        images.add(r['tampered'])
                    finished |= event == 'classical_complete' if classical else images == {True, False}
                    if event == 'gateway_session':
                        gateway_ok = r.get('status') == 'PASS' and r.get('error_code') == 0
                    if staged and event != "benchmark_complete":
                        continue
                    stages = ("A", "B") if staged else ("A",) if classical and ("A", 0, "keygen") in counts else (None,)
                    if finished and (gateway_ok or not full) and repetitions > 0 and all((stage, i, op) in counts for stage in stages for op in required for i in range(max(repetitions, sign_repetitions) if op == "dsa_sign" else repetitions)):
                        print(f'PASS: {len(counts)} measured operations on {device}.')
                        return
                raise SystemExit('Timed out waiting for a complete hardware run.')
        finally:
            export_run(directory)


if __name__ == '__main__':
    try:
        main()
    except serial.SerialException as error:
        sys.exit(str(error))
