import json
import tempfile
import unittest
from pathlib import Path

from scripts.benchmark_join import attach_energy
from scripts.campaign_method import PRIMITIVES, coverage, stats, validate


class MethodologyTests(unittest.TestCase):
    def test_energy_joins_only_matching_physical_window(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            keys = dict(run_id="abc", boot_id="abc", iteration=0, stage="A")
            row = dict(keys, operation="keygen", measurement_source="hardware", elapsed_us=2000)
            marker = dict(keys, event="marker_window", window_operation="keygen", sequence=0)
            (folder / "energy_manifest.json").write_text(json.dumps(dict(run_id="abc", instrument="fixture",
                boundary="rail", calibration="test", sample_rate_hz=1000, dropped_samples=0)))
            (folder / "trace.csv").write_text("time_s,voltage_v,current_a,marker\n0,3,1,0\n.001,3,1,1\n.002,3,1,1\n.003,3,1,1\n.004,3,1,0\n")
            attach_energy(folder, [marker], [row])
            self.assertAlmostEqual(row["energy_uj"], 6000)
            with self.assertRaises(ValueError):
                attach_energy(folder, [dict(marker, iteration=1)], [row])

    def test_warmups_and_endurance_bound(self):
        rows = [dict(iteration=i, stage="E", status="PASS", elapsed_us=10 if i>=0 else 9999) for i in range(-10,1000)]
        result = stats(rows)
        self.assertEqual((result["attempts"], result["max_us"]), (1000,10))
        self.assertAlmostEqual(result["zero_failure_upper_95"], .002991, places=6)

    def test_campaign_requires_complete_power_cycles_bound_to_plan(self):
        plan = dict(purpose="pilot", elf_sha256="a"*64, warmup=10, repetitions=100,
                    sign_repetitions=100, endurance_sessions=0, board="esp32", profile="full",
                    frozen_at=1, limits=dict(latency_us=None,ram_bytes=None,flash_bytes=None,energy_j=None))
        validate(plan)
        build = dict(plan, methodology_version=1)
        manifest = dict(plan=plan, plan_sha256="digest", operator_power_cycle=True,timestamp=2)
        records = [dict(event="benchmark_complete",status="PASS")]
        rows = [dict(stage=stage,operation=op,iteration=i,reset_reason=1)
                for stage,ops in [("A",PRIMITIVES),("B",PRIMITIVES),("C",["authenticated_session"]),("D",["image_valid","image_tampered"])]
                for op in ops for i in range(100)]
        self.assertTrue(coverage(plan,manifest,build,records,rows,"digest"))
        self.assertFalse(coverage(plan,manifest,build,records,rows[:-1],"digest"))
        self.assertFalse(coverage(plan,manifest,dict(build,elf_sha256="b"*64),records,rows,"digest"))
        self.assertFalse(coverage(plan,dict(manifest,operator_power_cycle=False),build,records,rows,"digest"))
        with self.assertRaises(ValueError):
            validate(dict(plan,purpose="final"))
