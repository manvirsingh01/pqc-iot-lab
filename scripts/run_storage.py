"""Shared run naming and reproducible derived files."""
import csv
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from scripts.analyse_results import summarise

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results/raw"
BOARDS = ("esp32", "esp32c3", "nrf52840", "pico2w", "l432kc", "host")
PROFILES = ("offline", "network", "full", "classical", "pilot")
SOURCES = {"hw": "hardware", "sim": "simulation", "host": "host"}


def folder_name(env, board, profile, timestamp, shortid):
    if env not in SOURCES or board not in BOARDS or profile not in PROFILES or not re.fullmatch("[0-9a-f]{8}", shortid):
        raise ValueError("Invalid run identity")
    stamp = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{env}_{board}_{profile}_{stamp}_{shortid}"


def new_run(env, board, profile_label, base=RAW, **metadata):
    now = datetime.now(timezone.utc).timestamp()
    identifier = metadata.get("run_id", uuid.uuid4().hex)
    directory = base / folder_name(env, board, profile_label, now, identifier[:8])
    directory.mkdir(parents=True, exist_ok=False)
    manifest = dict(timestamp=now, measurement_source=SOURCES[env], board=board,
                    profile_name=profile_label, capture_id=identifier, **metadata)
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return directory


def export_run(directory):
    records = directory / "records.jsonl"
    rows = [json.loads(line) for line in records.read_text().splitlines() if line.strip()]
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    events = {row.get("event"): row for row in rows if "event" in row}
    if "boot" in events:
        manifest["boot_id"] = events["boot"].get("run_id")
    if "build" in events:
        manifest["elf_sha256"] = events["build"].get("elf_sha256")
    if "classical_config" in events:
        config = events["classical_config"]
        manifest["classical_config"] = {k: config[k] for k in
            ("cpu_mhz", "hardware_mpi_enabled", "hardware_sha_enabled")}
    manifest["failed_events"] = sum(bool(row.get("event")) and "operation" not in row and row.get("status", "PASS") != "PASS" for row in rows)
    manifest.setdefault("energy_source", None)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    fields = dict.fromkeys(key for row in rows for key in row)
    with (directory / "events.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    summary = list(summarise([records]))
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
