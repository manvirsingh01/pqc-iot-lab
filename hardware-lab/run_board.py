"""Capture a fresh ESP32 benchmark boot and export its structured evidence."""
import csv
import json
import sys
import time
from pathlib import Path
from tempfile import mkdtemp

import serial


def main():
    action, device = sys.argv[1:]
    classical = action == 'bench-classical'
    required = {'keygen', 'sign', 'verify'} if classical else {
        'keygen', 'encapsulate', 'decapsulate', 'verify', 'verify_tampered'}
    full = action == 'check-full'
    if full:
        required.update({'dsa_keygen', 'dsa_sign'})
    gateway_ok = False
    base = Path('results/raw/esp32-hardware')
    base.mkdir(parents=True, exist_ok=True)
    with serial.Serial(device, 115200, timeout=1) as port:
        directory = Path(mkdtemp(prefix=action + '-', dir=base))
        print(f'Capturing in {directory}. If the board does not restart, press EN.', flush=True)
        rows = []
        counts = set()
        images = set()
        run = None
        repetitions = 0
        finished = False
        deadline = time.monotonic() + 600
        try:
            with (directory / 'serial.log').open('wb') as raw, (directory / 'records.jsonl').open('w') as records:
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
                    rows.append(r)
                    if 'repetitions' in r:
                        repetitions = r['repetitions']
                    if r.get('status', 'PASS') != 'PASS':
                        raise SystemExit(f'Board reported failure: {r}')
                    if 'elapsed_us' in r:
                        if r.get('measurement_source') != 'hardware':
                            raise SystemExit('Firmware must use the physical hardware profile.')
                        counts.add((r['iteration'], r['operation']))
                    if event == 'firmware_validation' and r['accepted'] != r['tampered']:
                        images.add(r['tampered'])
                    finished |= event == 'classical_complete' if classical else images == {True, False}
                    if event == 'gateway_session':
                        gateway_ok = r.get('status') == 'PASS' and r.get('error_code') == 0
                    if finished and (gateway_ok or not full) and repetitions > 0 and all((i, op) in counts for i in range(repetitions) for op in required):
                        print(f'PASS: {len(counts)} measured operations on {device}.')
                        return
                raise SystemExit('Timed out waiting for a complete hardware run.')
        finally:
            if rows:
                fields = dict.fromkeys(key for row in rows for key in row)
                with (directory / 'events.csv').open('w', newline='') as output:
                    writer = csv.DictWriter(output, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)


if __name__ == '__main__':
    try:
        main()
    except serial.SerialException as error:
        sys.exit(str(error))
