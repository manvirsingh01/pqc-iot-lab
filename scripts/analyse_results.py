import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.benchmark_join import stage_for

def summarise(paths):
    groups=defaultdict(list)
    for path in paths:
        manifest_path = path.parent / "manifest.json"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        elf = manifest.get("elf_sha256")
        with path.open() as f:
            for line in f:
                r=json.loads(line)
                if r.get("event") == "build":
                    elf = r.get("elf_sha256")
                if "operation" not in r or r.get("event") == "instrumentation": continue
                r.setdefault('measurement_source', r.get('environment', 'unknown'))
                r.setdefault('iteration', 0)
                r.setdefault('parameter_set', 'unspecified')
                r.setdefault('algorithm', 'unspecified')
                r["stage"] = stage_for(r, r["measurement_source"], elf)
                r["board"] = manifest.get("board", "unspecified")
                r["profile_name"] = manifest.get("profile_name", "unspecified")
                r["elf_sha256"] = elf
                r["run_id"] = r.get("run_id") or manifest.get("run_id") or path.parent.name
                r["boot_id"] = r.get("boot_id", r["run_id"])
                key=tuple(r.get(k) for k in ("measurement_source","board","profile_name","stage","elf_sha256","run_id","boot_id","algorithm","parameter_set","operation"))
                groups[key].append(r)
    for key, rows in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        measured=[r for r in rows if r["iteration"]>=0]
        times=sorted(r["elapsed_us"] for r in measured if r["status"]=="PASS" and r.get("elapsed_us") is not None)
        yield dict(zip(("source","board","profile","stage","elf_sha256","run_id","boot_id","algorithm","parameter_set","operation"),key),
            attempts=len(measured), successes=sum(r["status"]=="PASS" for r in measured), failures=sum(r["status"]!="PASS" for r in measured),
            warmup_failures=sum(r["status"]!="PASS" and r["iteration"]<0 for r in rows),
            mean_us=statistics.mean(times) if times and key[-1] != "dsa_sign" and (key[-3],key[-1]) != ("ML-DSA","sign") else None,
            median_us=statistics.median(times) if times else None,
            p95_us=times[math.ceil(.95*len(times))-1] if times else None,
            min_us=min(times) if times else None, max_us=max(times) if times else None,
            configuration_status="NOT_MEASURED")

def main():
    p=argparse.ArgumentParser(description="Primitive summaries; never infer device feasibility from host timings")
    p.add_argument("directory",type=Path); p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    migrated = set()
    for manifest in a.directory.glob("*/manifest.json"):
        legacy = json.loads(manifest.read_text()).get("legacy_folder")
        if legacy:
            migrated.add(legacy)
    paths = [p for p in a.directory.rglob("*.jsonl") if p.parent.name not in migrated]
    rows=list(summarise(paths))
    if not rows: p.error("no operation records found")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    print(a.output)

if __name__ == "__main__": main()
