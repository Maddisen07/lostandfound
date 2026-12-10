import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from src import agents, db, llm, matcher


class CoreWorkflowTests(unittest.TestCase):
    def setUp(self):
        self._orig_db = db.DB_PATH
        self._tmp_db = Path("test_lostfound_tmp.db")
        if self._tmp_db.exists():
            self._tmp_db.unlink()
        db.DB_PATH = self._tmp_db
        db.init()

    def tearDown(self):
        db.DB_PATH = self._orig_db
        if self._tmp_db.exists():
            self._tmp_db.unlink()

    def test_matcher_symmetry_and_no_duplicate_matches(self):
        now = time.time()
        # Finder reports 4 hours BEFORE owner realizes item is lost
        found_id = db.add_item(
            "found",
            "Black Backpack",
            "Red keychain",
            "",
            None,
            12.9756,
            77.6066,
            "finder@example.com",
            [1.0, 0.0, 0.0],
            event_ts=now - 4 * 3600,
        )
        lost_id = db.add_item(
            "lost",
            "Wildcraft Backpack",
            "Black with red keychain",
            "",
            None,
            12.9758,
            77.6068,
            "owner@example.com",
            [0.98, 0.1, 0.0],
            event_ts=now,
        )
        cands = matcher.find_candidates(db.get_item(lost_id), threshold=0.60, include_breakdown=True)
        self.assertEqual(len(cands), 1)
        score, lid, fid, bd = cands[0]
        self.assertEqual((lid, fid), (lost_id, found_id))
        self.assertGreater(bd["time"], 0.9)
        self.assertGreaterEqual(score, 0.60)

        db.save_match(lost_id, found_id, score, ["Q1?"], breakdown=bd)
        self.assertEqual(matcher.find_candidates(db.get_item(lost_id), threshold=0.60), [])

    def test_unknown_location_neutral_score(self):
        now = time.time()
        a = {"lat": None, "lon": None, "ts": now, "event_ts": now, "embedding": json.dumps([1.0, 0.0])}
        b = {"lat": 12.97, "lon": 77.59, "ts": now, "event_ts": now, "embedding": json.dumps([1.0, 0.0])}
        total, bd = matcher.score_pair(a, b)
        self.assertAlmostEqual(bd["location"], 0.5)
        self.assertAlmostEqual(total, 0.6 * 1.0 + 0.2 * 1.0 + 0.2 * 0.5, places=4)

    def test_verification_rate_limit_and_handover(self):
        now = time.time()
        lost_id = db.add_item("lost", "Watch", "Silver watch", "", None, None, None, "own@x.com", [1.0, 0.0], event_ts=now)
        found_id = db.add_item("found", "Watch", "Engraved ABC", "", None, None, None, "fnd@x.com", [1.0, 0.0], event_ts=now)
        mid = db.save_match(lost_id, found_id, 0.9, ["What engraving?"])

        # Blank submission should not consume an attempt
        blank = agents.submit_verification(mid, ["   "])
        self.assertEqual(blank["verdict"], "unsure")
        self.assertEqual(blank["attempts"], 0)

        # Two unsure attempts keep match pending
        with patch.object(llm, "ask_json", return_value={"confidence": 0.4, "verdict": "unsure", "reason": "Vague"}):
            r1 = agents.submit_verification(mid, ["Maybe letters"])
            r2 = agents.submit_verification(mid, ["Letters on back"])
        self.assertEqual(r1["verdict"], "unsure")
        self.assertEqual(r2["attempts"], 2)
        self.assertEqual(db.get_match(mid)["verdict"], "pending")

        # Third wrong attempt locks the match
        with patch.object(llm, "ask_json", return_value={"confidence": 0.1, "verdict": "rejected", "reason": "Wrong"}):
            r3 = agents.submit_verification(mid, ["XYZ"])
        self.assertEqual(r3["verdict"], "locked")
        self.assertEqual(db.get_match(mid)["verdict"], "locked")

        # Separate match verifies and closes both items
        mid2 = db.save_match(lost_id, found_id, 0.9, ["What engraving?"])
        with patch.object(llm, "ask_json", return_value={"confidence": 0.95, "verdict": "verified", "reason": "Exact"}):
            ok = agents.submit_verification(mid2, ["ABC"])
        self.assertEqual(ok["verdict"], "verified")
        self.assertEqual(db.get_item(lost_id)["status"], "recovered")
        self.assertEqual(db.get_item(found_id)["status"], "recovered")

    def test_mask_contact(self):
        self.assertEqual(agents.mask_contact("owner@example.com"), "ow***@example.com")
        self.assertEqual(agents.mask_contact(""), "anonymous")

    def test_fastapi_endpoints_and_shielding(self):
        now = time.time()
        db.add_item("found", "Secret Wallet", "Brown leather with $50", "", None, 12.97, 77.60, "finder@x.com", [1.0, 0.0], event_ts=now)
        client = TestClient(app)

        health = client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["ok"])

        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Lost &amp; Found Detective", home.text)

        state = client.get("/api/state").json()
        self.assertEqual(len(state["items"]), 1)
        self.assertTrue(state["items"][0]["shielded"])
        self.assertIsNone(state["items"][0]["description"])
        self.assertEqual(state["items"][0]["contact_masked"], "fi***@x.com")


if __name__ == "__main__":
    unittest.main()
