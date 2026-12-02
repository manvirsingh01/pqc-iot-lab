import json
import unittest
from host.mqtt_bridge import telemetry

class BridgeSchemaTests(unittest.TestCase):
    def test_identity_and_metadata(self):
        topic, payload=telemetry(b'{"temperature_c":23}', 'trial', 'board', 'session', 0)
        self.assertEqual(topic,'pqc-iot/trial/board/telemetry')
        self.assertFalse(json.loads(payload)['device_authenticated'])
    def test_rejections(self):
        for data in (b'[]',b'{"secret":"x"}',b'{"x":NaN}',b'{"x":{}}'):
            with self.assertRaises(ValueError):telemetry(data,'trial','board','session',0)
        with self.assertRaises(ValueError):telemetry(b'{"x":1}','bad/#','board','session',0)

class CampaignTests(unittest.TestCase):
    def test_unknown_never_passes(self):
        from scripts.evaluate_campaign import evaluate
        self.assertEqual(evaluate({'environment':'simulation'},{}),'NOT_RUN')
        self.assertEqual(evaluate({'environment':'hardware','port_status':'complete'},{}),'NOT_RUN')
    def test_fragment_reassembly(self):
        from host.fragments import Reassembler
        r=Reassembler()
        self.assertIsNone(r.feed('session',0,4,b'ab'))
        self.assertEqual(r.feed('session',2,4,b'cd'),b'abcd')
        r.feed('session',0,4,b'ab')
        with self.assertRaises(ValueError):r.feed('session',0,4,b'ab')

class EvidenceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(environment='hardware', port_status='complete', correctness=True,
                        attempts=100, failures=0, resets=0, physical_boots=3,
                        latency_us=10, ram_bytes=20, flash_bytes=30, energy_j=.1)
        self.limits = dict(latency_us=100, ram_bytes=100, flash_bytes=100, energy_j=1)

    def test_complete_evidence_and_budgets(self):
        from scripts.evaluate_campaign import evaluate
        self.assertEqual(evaluate(self.row, self.limits), 'PASS')
        self.row['ram_bytes'] = 101
        self.assertEqual(evaluate(self.row, self.limits), 'FAIL_RAM')

    def test_missing_counts_and_boots_do_not_pass(self):
        from scripts.evaluate_campaign import evaluate
        for key in ('failures', 'resets', 'physical_boots', 'attempts'):
            row = self.row.copy(); del row[key]
            self.assertEqual(evaluate(row, self.limits), 'NOT_RUN')
        self.row['physical_boots'] = 1
        self.assertEqual(evaluate(self.row, self.limits), 'NOT_RUN')

    def test_invalid_measurements_do_not_pass(self):
        from scripts.evaluate_campaign import evaluate
        for value in (float('nan'), float('inf'), -1, True, '10'):
            row = dict(self.row, energy_j=value)
            self.assertEqual(evaluate(row, self.limits), 'INVALID_EVIDENCE')
        self.assertEqual(evaluate(dict(self.row, failures=101), self.limits), 'INVALID_EVIDENCE')

    def test_pareto_does_not_compare_different_roles(self):
        from scripts.evaluate_campaign import pareto
        a = dict(self.row, role='endpoint', profile='idle', suite='baseline')
        b = dict(a, role='signer', ram_bytes=21)
        self.assertEqual(len(pareto([a,b])), 2)

    def test_supplied_manifest_is_evaluable(self):
        from pathlib import Path
        from scripts.evaluate_campaign import evaluate
        data = json.loads(Path('experiments/hardware/campaign.json').read_text())
        self.assertTrue(data['configurations'])
        self.assertTrue(all(evaluate(r, data['limits']) != 'PASS' for r in data['configurations']))
