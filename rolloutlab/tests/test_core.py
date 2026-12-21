import json
from pathlib import Path
import tempfile
import threading
import unittest

from rolloutlab.core import Conflict, Missing, Store, decision

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/"flags.db")
        self.flag=self.store.put("new_checkout",enabled=True,percentage=25,countries=[],denied_users=[])

    def test_stable_rollout_and_monotonic_cohorts(self):
        original={u:decision(self.flag,u)["enabled"] for u in map(str,range(1000))}
        self.assertEqual(original,{u:decision(self.flag,u)["enabled"] for u in original})
        raised=self.store.put("new_checkout",enabled=True,percentage=50,countries=[],
                              denied_users=[],expected_version=1)
        self.assertTrue(all(decision(raised,u)["enabled"] for u,was_on in original.items() if was_on))
        self.assertGreater(sum(decision(raised,u)["enabled"] for u in original),sum(original.values()))

    def test_boundaries_targeting_and_kill_switch(self):
        zero=self.store.put("new_checkout",enabled=True,percentage=0,countries=[],denied_users=[],expected_version=1)
        self.assertFalse(decision(zero,"alice")["enabled"])
        all_on=self.store.put("new_checkout",enabled=True,percentage=100,countries=["US"],
                              denied_users=["bob"],expected_version=2)
        self.assertEqual(decision(all_on,"alice","CA")["reason"],"country_not_allowed")
        self.assertEqual(decision(all_on,"bob","US")["reason"],"denied_user")
        self.assertTrue(decision(all_on,"alice","US")["enabled"])
        off=self.store.put("new_checkout",enabled=False,percentage=100,countries=[],
                           denied_users=[],expected_version=3)
        self.assertEqual(decision(off,"alice")["reason"],"disabled")

    def test_version_conflict_and_rollback_audit(self):
        self.store.put("new_checkout",enabled=False,percentage=0,countries=[],
                       denied_users=[],expected_version=1)
        with self.assertRaises(Conflict):
            self.store.put("new_checkout",enabled=True,percentage=10,countries=[],
                           denied_users=[],expected_version=1)
        restored=self.store.rollback("new_checkout",target_version=1,expected_version=2)
        self.assertEqual((restored.version,restored.percentage,restored.enabled),(3,25,True))
        self.assertEqual([h["action"] for h in self.store.history("new_checkout")],
                         ["create","update","rollback_to_1"])

    def test_persistence_and_cache_invalidation(self):
        self.store.get("new_checkout")
        self.store.put("new_checkout",enabled=False,percentage=0,countries=[],
                       denied_users=[],expected_version=1)
        self.assertFalse(self.store.get("new_checkout").enabled)
        self.assertEqual(Store(Path(self.temp.name)/"flags.db").get("new_checkout").version,2)

    def test_exposure_dedup_per_version(self):
        self.assertTrue(self.store.exposure("new_checkout","alice")["recorded"])
        self.assertFalse(self.store.exposure("new_checkout","alice")["recorded"])
        self.store.put("new_checkout",enabled=False,percentage=0,countries=[],
                       denied_users=[],expected_version=1)
        self.assertTrue(self.store.exposure("new_checkout","alice")["recorded"])
        self.assertEqual([r["unique_users"] for r in self.store.exposure_count("new_checkout")],[1,1])

    def test_concurrent_version_updates_only_one_wins(self):
        successes=[];errors=[]
        def update():
            try:successes.append(self.store.put("new_checkout",enabled=False,percentage=0,
                                                  countries=[],denied_users=[],expected_version=1))
            except Conflict as exc:errors.append(exc)
        threads=[threading.Thread(target=update) for _ in range(12)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual((len(successes),len(errors),self.store.get("new_checkout").version),(1,11,2))

if __name__=="__main__":unittest.main()
