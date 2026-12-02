"""Restore/check exact source revisions from dependencies.lock."""
import argparse
import json
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(); p.add_argument("--check",action="store_true"); a=p.parse_args()
    lock=json.loads((ROOT/"dependencies.lock").read_text())
    for name in ("mlkem-native","mldsa-native"):
        target=ROOT/"third_party"/name; item=lock[name]
        if not target.exists() or (target.is_dir() and not any(target.iterdir())):
            if a.check: raise SystemExit("missing dependency: "+name)
            target.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run(["git","clone","--no-checkout",item["repository"],str(target)],check=True)
            subprocess.run(["git","-C",str(target),"checkout","--detach",item["commit"]],check=True)
        actual=subprocess.check_output(["git","-C",str(target),"rev-parse","HEAD"],text=True).strip()
        dirty=subprocess.check_output(["git","-C",str(target),"status","--porcelain"],text=True).strip()
        if actual!=item["commit"] or dirty:
            raise SystemExit("dependency revision mismatch or local edits: "+name)
        print(name+" "+actual)

if __name__ == "__main__": main()
