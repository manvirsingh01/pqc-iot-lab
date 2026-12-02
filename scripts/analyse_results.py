import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

def summarise(paths):
    groups=defaultdict(list)
    for path in paths:
        with path.open() as f:
            for line in f:
                r=json.loads(line)
                if "operation" not in r or r.get("event") == "instrumentation": continue
                r.setdefault('measurement_source', r.get('environment', 'unknown'))
                r.setdefault('iteration', 0)
                r.setdefault('parameter_set', 'unspecified')
                r.setdefault('algorithm', 'unspecified')
                key=tuple(r.get(k) for k in ("measurement_source","algorithm","parameter_set","operation"))
                groups[key].append(r)
    for key, rows in sorted(groups.items()):
        measured=[r for r in rows if r["iteration"]>=0]
        times=sorted(r["elapsed_us"] for r in measured if r["status"]=="PASS" and r.get("elapsed_us") is not None)
        yield dict(zip(("source","algorithm","parameter_set","operation"),key),
            attempts=len(measured), successes=sum(r["status"]=="PASS" for r in measured), failures=sum(r["status"]!="PASS" for r in measured),
            warmup_failures=sum(r["status"]!="PASS" and r["iteration"]<0 for r in rows),
            mean_us=statistics.mean(times) if times else None,
            median_us=statistics.median(times) if times else None,
            p95_us=times[math.ceil(.95*len(times))-1] if times else None,
            min_us=min(times) if times else None, max_us=max(times) if times else None,
            configuration_status="NOT_MEASURED")

def main():
    p=argparse.ArgumentParser(description="Primitive summaries; never infer device feasibility from host timings")
    p.add_argument("directory",type=Path); p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(); rows=list(summarise(a.directory.rglob("*.jsonl")))
    if not rows: p.error("no operation records found")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    print(a.output)

if __name__ == "__main__": main()
