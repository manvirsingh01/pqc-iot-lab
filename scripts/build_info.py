"""Snapshot the provenance of a completed ESP-IDF build."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

directory = Path(sys.argv[1])
project = json.loads((directory / "project_description.json").read_text())
elf = directory / project["app_elf"]
info = dict(elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest(),
            git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            tracked_changes=bool(subprocess.check_output(["git", "diff", "--name-only", "HEAD"])),
            sdkconfig_defaults=project["config_defaults"].split(";"),
            sdkconfig_sha256=hashlib.sha256(Path(project["config_file"]).read_bytes()).hexdigest(),
            target=project["target"], elf=elf.name)
(directory / "BUILD_INFO.json").write_text(json.dumps(info, indent=2) + "\n")
