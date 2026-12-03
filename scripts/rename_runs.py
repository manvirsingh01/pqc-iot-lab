"""Copy legacy host, QEMU and board captures into the canonical raw tree."""
import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_storage import RAW, PROFILES, SOURCES, export_run, folder_name


def migrate(source, raw):
    manifest = source / "manifest.json"
    data = json.loads(manifest.read_text()) if manifest.exists() else {}
    if "profile_name" in data and "timestamp" in data and source.name.startswith(("host_", "sim_", "hw_")):
        return
    files = sorted(source.glob("*.jsonl"))
    if not files:
        return
    records = [json.loads(line) for path in files for line in path.read_text().splitlines()]
    boot = next((r for r in records if r.get("event") == "boot"), {})
    src = data.get("measurement_source") or next((r["measurement_source"] for r in records if "measurement_source" in r), None)
    env = next((e for e, label in SOURCES.items() if src == label), None)
    if env is None:
        raise ValueError(f"Unknown measurement source in {source}")
    board = data.get("board") or data.get("target") or boot.get("target", "host" if env == "host" else "esp32")
    profile = "offline"
    if env == "host":
        profile = "pilot"
    elif boot.get("profile") == "classical" or source.name.startswith("bench-classical"):
        profile = "classical"
    elif source.name.startswith("check-full") or any(r.get("operation") == "dsa_sign" for r in records):
        profile = "full"
    elif any(r.get("event") == "gateway_session" for r in records):
        profile = "network"
    declared = data.get("profile_name") or data.get("profile")
    if isinstance(declared, str) and declared in PROFILES:
        profile = declared
    identifier = data.get("run_id") or (source.name[5:] if source.name.startswith("qemu-") else boot.get("run_id", ""))
    short = identifier[:8] if re.fullmatch("[a-f0-9]{8,}", identifier) else hashlib.sha256(source.name.encode()).hexdigest()[:8]
    reference = manifest if manifest.exists() else files[0]
    stamp = data.get("timestamp", reference.stat().st_mtime)
    if isinstance(stamp, str):
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError(f"Missing timezone in {source}")
        stamp = parsed.timestamp()
    dest = raw / folder_name(env, board, profile, stamp, short)
    if dest.exists():
        if json.loads((dest / "manifest.json").read_text()).get("legacy_folder") == source.name:
            digest = hashlib.sha256()
            for path in files:
                digest.update(path.read_bytes())
            if hashlib.sha256((dest / "records.jsonl").read_bytes()).digest() == digest.digest():
                return
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=raw) as temp:
        stage = Path(temp) / "run"
        shutil.copytree(source, stage)
        if not (stage / "records.jsonl").exists():
            with (stage / "records.jsonl").open("xb") as out:
                for path in files:
                    with path.open("rb") as srcfile:
                        shutil.copyfileobj(srcfile, out)
                    (stage / path.name).unlink()
        data.update(timestamp_source="manifest" if "timestamp" in data else "legacy file mtime proxy",
                    timestamp=stamp, legacy_folder=source.name, board=board, profile_name=profile,
                    measurement_source=src, capture_id=identifier, boot_id=boot.get("run_id"))
        (stage / "manifest.json").write_text(json.dumps(data, indent=2) + "\n")
        export_run(stage)
        stage.rename(dest)
    print(dest.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="*", type=Path, default=[RAW])
    parser.add_argument("--raw", type=Path, default=RAW)
    args = parser.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    for base in args.sources:
        folders = sorted(set(p.parent for p in base.rglob("*.jsonl")))
        for folder in folders:
            migrate(folder, args.raw)
