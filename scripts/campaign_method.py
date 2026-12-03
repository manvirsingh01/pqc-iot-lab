"""Freeze a wireless experiment before capture, join its runs and evaluate the evidence."""
import argparse
import csv
import hashlib
import json
import math
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.benchmark_join import joined
from scripts.evaluate_campaign import DIMENSIONS, evaluate, finite_nonnegative
from scripts.run_storage import RAW

PRIMITIVES = ("keygen", "encapsulate", "decapsulate", "verify", "verify_tampered", "dsa_keygen", "dsa_sign")


def validate(plan):
    final = plan["purpose"] == "final"
    if plan["purpose"] not in ("pilot", "final") or not re.fullmatch("[0-9a-f]{64}", plan["elf_sha256"]):
        raise ValueError("Specify purpose and full ELF SHA-256")
    for name, floor in (("warmup", 10), ("repetitions", 1000 if final else 100), ("sign_repetitions", 100)):
        if type(plan[name]) is not int or plan[name] < floor:
            raise ValueError(f"{name} must be at least {floor}")
    e = plan["endurance_sessions"]
    if type(e) is not int or (e != 0 and e < 1000):
        raise ValueError("Choose zero or at least 1000 endurance trials")
    for field in DIMENSIONS:
        value = plan["limits"][field]
        if not finite_nonnegative(value) and (final or value is not None):
            raise ValueError(f"Invalid {field} budget")
    if plan["board"] != "esp32" or plan["profile"] != "full":
        raise ValueError("Wireless campaign runner expects esp32/full")


def read_plan(path):
    plan = json.loads(path.read_text())
    validate(plan)
    if not finite_nonnegative(plan.get("frozen_at")):
        raise ValueError("Freeze the plan before capture")
    return plan


def coverage(plan, manifest, build, records, rows, digest):
    if any(r.get("status", "PASS") != "PASS" for r in records):
        return False
    if any(r.get("reset_reason") != 1 for r in rows if r["stage"] in ("A","B")):
        return False
    if manifest.get("plan_sha256") != digest or manifest.get("operator_power_cycle") is not True:
        return False
    if manifest.get("plan") != plan or manifest["timestamp"] < plan["frozen_at"]:
        return False
    if any(build.get(k) != plan[k] for k in ("elf_sha256", "warmup", "repetitions")) or build.get("methodology_version") != 1:
        return False
    if not records or records[-1].get("event") != "benchmark_complete" or records[-1].get("status") != "PASS":
        return False
    required = {(s, op): max(plan["repetitions"], plan["sign_repetitions"]) if op == "dsa_sign" else plan["repetitions"]
                for s in ("A", "B") for op in PRIMITIVES}
    required.update({("C", "authenticated_session"): plan["repetitions"], ("D", "image_valid"): plan["repetitions"],
                     ("D", "image_tampered"): plan["repetitions"]})
    if plan["endurance_sessions"]:
        required["E", "authenticated_session"] = plan["endurance_sessions"]
    order = list(dict.fromkeys(r["stage"] for r in rows))
    if order != list("ABCDE" if plan["endurance_sessions"] else "ABCD"):
        return False
    observed = defaultdict(set)
    for r in rows:
        if r["iteration"] >= 0:
            observed[r["stage"], r["operation"]].add(r["iteration"])
            if r["stage"] == "E" and r.get("interrupted") is not (r["iteration"] % 100 == 0):
                return False
    return observed.keys() == required.keys() and all(observed[k] == set(range(n)) for k,n in required.items())


def stats(rows):
    measured = [r for r in rows if r["iteration"] >= 0]
    times = sorted(r["elapsed_us"] for r in measured if r["status"] == "PASS" and r["elapsed_us"] is not None)
    failures = sum(r["status"] != "PASS" for r in measured)
    result = dict(attempts=len(measured), failures=failures, timed_successes=len(times),
                  warmup_failures=sum(r["status"] != "PASS" for r in rows if r["iteration"] < 0),
                  median_us=statistics.median(times) if times else None,
                  p95_us=times[math.ceil(.95*len(times))-1] if times else None,
                  min_us=min(times,default=None), max_us=max(times,default=None))
    if rows[0]["stage"] == "E" and measured and not failures:
        result["zero_failure_upper_95"] = -math.expm1(math.log(.05)/len(measured))
    return result


def report(folders, output, plan_path=None, resources=None):
    output = output.resolve()
    if output == RAW or RAW in output.parents or any(output == f.resolve() or f.resolve() in output.parents for f in folders):
        raise ValueError("Derived outputs must be outside raw captures")
    plan = read_plan(plan_path) if plan_path else None
    digest = hashlib.sha256(plan_path.read_bytes()).hexdigest() if plan else None
    all_rows, complete, summaries = [], [], []
    event_failures = 0
    seen_boots = set()
    for folder in folders:
        manifest, build, records, rows = joined(folder)
        event_failures += sum("operation" not in r and r.get("event") not in ("gateway_session", "firmware_validation")
                              and r.get("status", "PASS") != "PASS" for r in records)
        if not rows:
            raise ValueError(f"No measurements in {folder}")
        if plan and (manifest["board"], manifest["profile_name"], manifest["measurement_source"], build.get("elf_sha256")) != (plan["board"],plan["profile"],"hardware",plan["elf_sha256"]):
            raise ValueError("Selected capture does not match frozen configuration")
        boots = {(r["measurement_source"], r["run_id"], r["boot_id"]) for r in rows}
        if seen_boots & boots:
            raise ValueError("Duplicate boot across inputs")
        seen_boots.update(boots)
        complete.append(bool(plan and coverage(plan, manifest, build, records, rows, digest)))
        all_rows.extend(rows)
    pooled = bool(plan and len(folders) >= 3 and all(complete))
    groups = defaultdict(list)
    labels = ("measurement_source","board","profile","elf_sha256","stage","operation_category","algorithm","parameter_set","operation")
    for r in all_rows:
        identity = tuple(r[k] for k in labels)
        groups[identity + (None if pooled else r["run_id"], None if pooled else r["boot_id"])].append(r)
    for identity, rows in groups.items():
        summaries.append(dict(zip((*labels,"run_id","boot_id"),identity),
                              boot_count=len({(r["run_id"],r["boot_id"]) for r in rows}), **stats(rows)))
    assessment = {"status":"NOT_RUN","complete_boots":sum(complete),"plan_sha256":digest,
                  "observed_failed_measurements":sum(r["status"] != "PASS" for r in all_rows),
                  "observed_failed_events":event_failures}
    if plan:
        session = [r for r in all_rows if r["stage"] == "C" and r["iteration"] >= 0]
        failures = sum(r["status"] != "PASS" for r in all_rows)
        energy = [r["energy_uj"] for r in session]
        boundaries = {r.get("boundary") for r in session}
        metrics = dict(environment="hardware", port_status="complete", attempts=sum(r["iteration"] >= 0 for r in all_rows),
                       physical_boots=sum(complete), failures=failures, resets=0,
                       correctness=not any(r["status"]=="FAIL_CORRECTNESS" for r in all_rows),
                       latency_us=stats(session)["p95_us"] if session else None,
                       energy_j=max(energy)/1e6 if energy and None not in energy and len(boundaries)==1 and None not in boundaries else None)
        if resources:
            measured = json.loads(resources.read_text())
            if measured["elf_sha256"] != plan["elf_sha256"] or not measured.get("measurement_source") == "hardware" or not measured.get("provenance"):
                raise ValueError("Provide hardware resource provenance for the selected ELF")
            metrics.update({k:measured[k] for k in ("ram_bytes","flash_bytes")})
        status = evaluate(metrics, plan["limits"]) if pooled or failures else "NOT_RUN"
        if event_failures and status == "NOT_RUN":
            status = "FAIL_RELIABILITY"
        assessment.update(metrics=metrics, status=status)
    output.mkdir(parents=True,exist_ok=True)
    # Align operation categories for inspection, keeping unlike workloads visible.
    classical = defaultdict(list)
    for row in summaries:
        if row["algorithm"] == "ECDSA":
            classical[row["board"], row["measurement_source"], row["operation_category"]].append(row)
    comparisons = []
    for row in summaries:
        if row["algorithm"] not in ("ML-KEM", "ML-DSA"):
            continue
        for baseline in classical[row["board"],row["measurement_source"],row["operation_category"]]:
            pair = {k:row[k] for k in ("board","measurement_source","operation_category")}
            for prefix, item in (("pqc",row),("classical",baseline)):
                for k in ("algorithm","parameter_set","stage","profile","elf_sha256","run_id","boot_id",
                          "boot_count","attempts","median_us","p95_us"):
                    pair[f"{prefix}_{k}"] = item[k]
            pair["same_stage"] = row["stage"] == baseline["stage"]
            comparisons.append(pair)
    for name,data in (("joined.csv",all_rows),("summary.csv",summaries),("comparison.csv",comparisons)):
        with (output/name).open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=dict.fromkeys(k for r in data for k in r))
            writer.writeheader()
            writer.writerows(data)
    (output/"evaluation.json").write_text(json.dumps(assessment,indent=2)+"\n")
    return assessment


def check_factor(paths, factor):
    configs = []
    for path in paths:
        values = {}
        for line in path.read_text().splitlines():
            if line.startswith("CONFIG_") and "=" in line:
                name, value = line.split("=", 1)
                values[name] = value
        configs.append(values)
    left, right = configs
    changed = {k for k in left.keys() | right.keys() if left.get(k, "n") != right.get(k, "n")}
    if changed != {factor}:
        raise ValueError(f"Expected only {factor} to change. Changed keys: {sorted(changed)}")
    print(f"Single sdkconfig difference verified: {factor}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    compare=sub.add_parser("check-factor")
    compare.add_argument("configs", type=Path, nargs=2)
    compare.add_argument("--factor", required=True)
    freeze=sub.add_parser("freeze")
    freeze.add_argument("draft",type=Path)
    freeze.add_argument("output",type=Path)
    join=sub.add_parser("report")
    join.add_argument("runs",type=Path,nargs="+")
    join.add_argument("--output",type=Path,required=True)
    join.add_argument("--plan",type=Path)
    join.add_argument("--resources",type=Path)
    args=parser.parse_args()
    if args.action == "check-factor":
        check_factor(args.configs, args.factor)
    elif args.action=="freeze":
        plan=json.loads(args.draft.read_text())
        validate(plan)
        plan["frozen_at"]=time.time()
        with args.output.open("x") as f:
            json.dump(plan,f,indent=2)
    else:
        print(json.dumps(report(args.runs,args.output,args.plan,args.resources),indent=2))


if __name__=="__main__":
    main()
