import csv
import json
import tempfile
import unittest
from pathlib import Path

from host.web_server import run_info
from scripts.merge_board_results import merge
from scripts.rename_runs import migrate


class RunStorageTests(unittest.TestCase):
    def test_failed_legacy_boot_remains_visible_after_copy_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "check-full-legacy"
            source.mkdir()
            rows = [
                dict(event="boot", target="esp32", run_id="1234abcd"),
                dict(measurement_source="hardware", operation="dsa_sign",
                     iteration=0, status="PASS", elapsed_us=135),
                dict(event="gateway_session", status="FAIL_RELIABILITY", error_code=-1),
            ]
            records = source / "records.jsonl"
            records.write_text("".join(json.dumps(r) + "\n" for r in rows))
            raw = root / "raw"
            raw.mkdir()
            migrate(source, raw)
            migrate(source, raw)
            folder, = raw.iterdir()
            self.assertEqual(records.read_bytes(), (folder / records.name).read_bytes())
            info = run_info(folder)
            self.assertEqual(info["failures"], 1)
            self.assertIsNone(info["summary"][0]["mean_us"])
            self.assertEqual(info["summary"][0]["p95_us"], 135)
            merge([folder / "events.csv"], root / "merged.csv")
            with (root / "merged.csv").open() as f:
                events = list(csv.DictReader(f))
            self.assertEqual(len(events), 3)
            self.assertEqual(events[-1]["run_folder"], folder.name)
            self.assertEqual(events[-1]["status"], "FAIL_RELIABILITY")
