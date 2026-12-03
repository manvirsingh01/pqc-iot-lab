"""Evaluate explicit hardware evidence; missing or invalid values never pass."""
import argparse
import json
import math
from pathlib import Path

DIMENSIONS = ('latency_us', 'ram_bytes', 'flash_bytes', 'energy_j')


def finite_nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def count(value):
    return type(value) is int and value >= 0


def evaluate(row, limits):
    if row.get('environment') != 'hardware':
        return 'NOT_RUN'
    if row.get('port_status') != 'complete':
        return 'PORT_INCOMPLETE'
    if row.get('correctness') is False:
        return 'FAIL_CORRECTNESS'
    if row.get('correctness') is not True:
        return 'NOT_RUN'
    for key in ('attempts', 'failures', 'resets', 'physical_boots'):
        if key not in row:
            return 'NOT_RUN'
        if not count(row[key]):
            return 'INVALID_EVIDENCE'
    if row['failures'] > row['attempts']:
        return 'INVALID_EVIDENCE'
    if row['resets']:
        return 'FAIL_RESET'
    if row['failures']:
        return 'FAIL_RELIABILITY'
    for key in DIMENSIONS:
        if row.get(key) is None or limits.get(key) is None:
            return 'NOT_RUN'
        if not finite_nonnegative(row[key]) or not finite_nonnegative(limits[key]):
            return 'INVALID_EVIDENCE'
    for key, default in (('minimum_attempts', 100), ('minimum_boots', 3)):
        if not count(limits.get(key, default)) or limits.get(key, default) < 1:
            return 'INVALID_EVIDENCE'
    if row['attempts'] < limits.get('minimum_attempts', 100):
        return 'NOT_RUN'
    if row['physical_boots'] < max(3, limits.get('minimum_boots', 3)):
        return 'NOT_RUN'
    for key, failure in zip(DIMENSIONS, ('FAIL_DEADLINE', 'FAIL_RAM', 'FAIL_FLASH', 'FAIL_ENERGY')):
        if row[key] > limits[key]:
            return failure
    return 'PASS'


def pareto(rows):
    # Only compare configurations with the same declared role/workload/algorithms.
    group = ('role', 'profile', 'suite')
    return [r for r in rows if not any(
        all(o.get(k) == r.get(k) for k in group)
        and all(o[k] <= r[k] for k in DIMENSIONS)
        and any(o[k] < r[k] for k in DIMENSIONS)
        for o in rows)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    data = json.loads(args.evidence.read_text())
    if not isinstance(data.get('limits'), dict) or not isinstance(data.get('configurations'), list):
        parser.error('expected limits object and configurations list')
    rows = data['configurations']
    for row in rows:
        row['status'] = evaluate(row, data['limits'])
    print(json.dumps(dict(configurations=rows,
                         pareto=pareto([r for r in rows if r['status'] == 'PASS'])), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
