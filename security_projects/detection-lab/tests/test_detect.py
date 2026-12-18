import sys
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from detect import load_events,load_rules,detect,run

class DetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events=load_events(ROOT/'fixtures/events.jsonl')
        cls.rules=load_rules(ROOT/'rules')
    def test_expected_alerts_and_evidence(self):
        alerts=detect(self.events,self.rules)
        self.assertEqual(len(alerts),4)
        self.assertEqual({a['rule'] for a in alerts},{r['title'] for r in self.rules})
        ids={e['event_id'] for e in self.events}
        self.assertTrue(all(set(a['evidence_event_ids'])<=ids for a in alerts))
    def test_outside_window_is_not_spray(self):
        alerts=detect(self.events,self.rules)
        self.assertFalse(any(a['identity']==['203.0.113.30'] for a in alerts))
    def test_reject_duplicate_id(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'bad.jsonl';line=(ROOT/'fixtures/events.jsonl').read_text().splitlines()[0]
            p.write_text(line+'\n'+line+'\n')
            with self.assertRaisesRegex(ValueError,'duplicate'):load_events(p)
    def test_run_creates_reproducible_summary(self):
        with tempfile.TemporaryDirectory() as temp:
            s=run(ROOT/'fixtures/events.jsonl',temp)
            self.assertEqual((s['events'],s['rules'],s['alerts']),(19,4,4))
            self.assertTrue((Path(temp)/'alerts.json').exists())

if __name__=='__main__':unittest.main()
