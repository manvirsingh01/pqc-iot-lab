"""Join one run's immutable measurements, counter diagnostics and marker windows."""
from collections import Counter
import csv
import json
import math
from pathlib import Path

from scripts.integrate_energy import integrate

LEGACY_CONCURRENT_ELF = "d8698745672b76b15c1f814bc1ce143cf62e1bc46f32715027d73b45b9ffb606"
KEY = ("run_id", "boot_id", "stage", "iteration", "operation")


def key(row):
    return tuple(row[k] for k in KEY)


def stage_for(row, source, elf):
    if row.get("stage") in ("A", "B", "C", "D", "E"):
        return row["stage"]
    if row.get("event") == "gateway_session":
        return "C"
    if row.get("event") == "firmware_validation":
        return "D"
    if source == "host" or row.get("algorithm") == "ECDSA":
        return "A"
    if elf == LEGACY_CONCURRENT_ELF:
        return "B"
    return "unclassified"


def attach_energy(folder, records, rows):
    trace = folder / "trace.csv"
    if not trace.exists():
        return
    meta = json.loads((folder / "energy_manifest.json").read_text())
    rate = meta["sample_rate_hz"]
    if not all(meta.get(k) for k in ("instrument", "boundary", "calibration")) or not math.isfinite(rate) or rate <= 0 or meta["dropped_samples"] != 0:
        raise ValueError("Incomplete energy provenance or dropped samples")
    markers = [r for r in records if r.get("event") == "marker_window"]
    if not markers or meta["run_id"] != markers[0]["run_id"]:
        raise ValueError("Trace needs a matching run and complete firmware marker sequence")
    measured = {key(r):r for r in rows}
    pulse = []
    number = 0
    previous = None
    with trace.open(newline="") as f:
        for sample in csv.DictReader(f):
            t = float(sample["time_s"])
            if not math.isfinite(t) or (previous is not None and not 0 < t-previous <= 2/rate):
                raise ValueError("Trace contains a timestamp gap or discontinuity")
            signal = sample["marker"]
            if signal not in ("0", "1") or (previous is None and signal == "1"):
                raise ValueError("Expected a digital marker trace beginning at idle")
            previous = t
            if signal == "1":
                pulse.append(sample)
                continue
            if not pulse:
                continue
            if number >= len(markers) or markers[number]["sequence"] != number:
                raise ValueError("Extra pulse or missing firmware marker")
            m = markers[number]
            k = (m["run_id"], m.get("boot_id", m["run_id"]), m["stage"], m["iteration"], m["window_operation"])
            energy = integrate(pulse)
            row = measured.get(k)
            if row is None and m["iteration"] >= 0:
                raise ValueError("Marker has no timed measurement")
            if row is not None:
                if row["measurement_source"] != "hardware" or row.get("energy_uj") is not None or row.get("elapsed_us") is None:
                    raise ValueError("Ambiguous energy measurement")
                duration = energy["duration_s"]
                if abs(duration-row["elapsed_us"]/1e6) > 2/rate + duration*.01:
                    raise ValueError("GPIO pulse duration disagrees with timer")
                row.update(energy_uj=energy["energy_uj"], energy_source=meta["instrument"], boundary=meta["boundary"],
                           calibration=meta["calibration"], sample_rate_hz=rate, marker_sequence=number,
                           marker_start_s=float(pulse[0]["time_s"]), marker_end_s=float(pulse[-1]["time_s"]))
            number += 1
            pulse.clear()
    if pulse or number != len(markers):
        raise ValueError("Incomplete marker trace")


def joined(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    records = [json.loads(line) for line in (folder / "records.jsonl").read_text().splitlines()]
    source = manifest["measurement_source"]
    boot_events = [r for r in records if r.get("event") == "boot"]
    builds = [r for r in records if r.get("event") == "build"]
    if len(boot_events) > 1 or len(builds) > 1:
        raise ValueError(f"Restart or multiple firmware builds in {folder}")
    run = boot_events[0]["run_id"] if boot_events else manifest.get("run_id")
    build = builds[0] if builds else {}
    elf = build.get("elf_sha256")
    if manifest.get("elf_sha256") not in (None, elf):
        raise ValueError("Manifest and boot ELF disagree")
    ticks = {}
    rows = []
    seen = set()
    for record in records:
        if record.get("run_id", run) != run or record.get("measurement_source", source) != source:
            raise ValueError(f"Run or source mismatch in {folder}")
        event = record.get("event")
        if "operation" not in record and event not in ("gateway_session", "firmware_validation"):
            continue
        row = dict(record, run_id=run, boot_id=record.get("boot_id", run), measurement_source=source,
                   board=manifest["board"], profile=manifest["profile_name"], elf_sha256=elf,
                   run_folder=folder.name, stage=stage_for(record, source, elf))
        if "operation" not in row:
            row["operation"] = "authenticated_session" if event == "gateway_session" else "image_tampered" if row["tampered"] else "image_valid"
        row.setdefault("iteration", 0)
        if event == "instrumentation":
            if key(row) in ticks:
                raise ValueError("Duplicate counter key")
            ticks[key(row)] = row["counter_ticks"]
            continue
        row.setdefault("algorithm", "PQC session" if row["stage"] in ("C", "E") else "ML-DSA" if row["stage"] == "D" else "unspecified")
        row.setdefault("parameter_set", "unspecified")
        identity = (*key(row), row["algorithm"], row["parameter_set"])
        if identity in seen:
            raise ValueError(f"Duplicate measurement {identity}")
        seen.add(identity)
        row["operation_category"] = {"dsa_keygen": "keygen", "dsa_sign": "sign"}.get(row["operation"], row["operation"])
        rows.append(row)
    if ticks:
        candidates = Counter(key(r) for r in rows)
        if any(candidates[k] != 1 for k in ticks):
            raise ValueError("Counter does not identify a unique measurement")
    for row in rows:
        row["counter_ticks"] = ticks.pop(key(row), None)
        for field in ("cycles", "energy_uj", "energy_source", "elapsed_us", "tx_bytes", "rx_bytes", "sensor_deadline_misses"):
            row.setdefault(field, None)
    if ticks:
        raise ValueError("Counter event has no matching measurement")
    attach_energy(folder, records, rows)
    return manifest, build, records, rows
