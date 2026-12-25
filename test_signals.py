from copy import deepcopy
import json
from pathlib import Path
import unittest

from signals import Board, priority, review


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("example.json").read_text(encoding="utf-8"))
        self.start, self.partial, self.third, self.fourth = self.data["scans"]
        self.board = Board("firm-a")
        self.board.ingest(self.start)

    def test_weekly_review(self):
        result = review(self.data)
        self.assertEqual(result["event_counts"], {
            "baseline": 5, "missing": 1, "removed": 1, "revised": 1,
            "new": 2, "text_added": 1
        })
        self.assertEqual(result["shortlists"]["firm-a"], ["p6", "p1", "p7"])
        self.assertEqual(result["retained_proposal_numbers"], [1])
        rating = result["ratings"][0]
        self.assertEqual((rating["novelty"], rating["score"]), (2, 70))

    def test_distinct_id_coverage_and_duplicate_conflict(self):
        self.partial["jobs"].append(deepcopy(self.partial["jobs"][0]))
        result = self.board.ingest(self.partial)
        self.assertEqual(result["distinct"], 2)
        self.assertEqual(result["text_per_saved"], 1)
        self.assertEqual(result["text_per_listed"], 0.4)
        self.assertFalse(result["events"])
        self.third["jobs"].append({**self.third["jobs"][0], "title": "Conflicting"})
        result = self.board.ingest(self.third)
        self.assertIn("conflicting_id", result["issues"])
        self.assertFalse(result["events"])

    def test_exact_twenty_percent_drop_is_allowed(self):
        scan = {**self.partial, "reported": 4, "jobs": self.start["jobs"][:4]}
        self.assertEqual(self.board.ingest(scan)["events"], {"p5": ["missing"]})

    def test_incompleteness_prevents_removal(self):
        self.board.ingest(self.third)
        for reason, patch in [
            ("scope_change", {"scope": "subset"}),
            ("parse_error", {"parse_ok": False}),
            ("count_mismatch", {"reported": 20}),
            ("large_drop", {"jobs": self.fourth["jobs"][:3], "reported": 3})
        ]:
            board = deepcopy(self.board)
            result = board.ingest({**self.fourth, **patch})
            self.assertIn(reason, result["issues"])
            self.assertFalse(result["events"])
            self.assertFalse(board.postings["p3"].removed)

    def test_two_observations_at_least_one_day_apart(self):
        self.board.ingest(self.third)
        early = {**self.fourth, "at": "2032-04-04T05:59:59+08:00"}
        self.assertNotIn("p3", self.board.ingest(early)["events"])
        self.assertEqual(self.board.ingest(self.fourth)["events"]["p3"], ["removed"])
        restored = {**self.start, "at": "2032-04-05T06:00:00+08:00"}
        self.assertEqual(self.board.ingest(restored)["events"]["p3"], ["reopened"])

    def test_positive_partial_sighting_breaks_missing_streak(self):
        self.board.ingest(self.third)
        self.board.ingest({**self.start, "reported": 10, "at": "2032-04-03T20:00:00+08:00"})
        self.assertEqual(self.board.ingest(self.fourth)["events"]["p3"], ["missing"])

    def test_repost_and_missing_body_are_distinct_from_edits(self):
        jobs = deepcopy(self.start["jobs"])
        jobs[0]["id"] = "alternative"
        jobs[1]["description"] = ""
        jobs[2]["title"] = " Workshop    coordinator  "
        result = self.board.ingest({**self.third, "jobs": jobs})
        self.assertEqual(result["events"], {"alternative": ["possible_repost"], "p1": ["missing"]})
        self.assertTrue(self.board.postings["p2"].details["description"])

    def test_non_comparable_first_scan_does_not_set_a_baseline(self):
        board = Board("firm-a")
        board.ingest(self.partial)
        self.assertIsNone(board.scope)
        self.assertEqual(board.ingest(self.third)["events"]["p1"], ["baseline"])
        with self.assertRaisesRegex(ValueError, "order"):
            board.ingest(self.start)
        with self.assertRaisesRegex(ValueError, "offset"):
            board.ingest({**self.fourth, "at": "2032-04-10"})

    def test_baseline_omits_timing_and_review_can_retain_none(self):
        proposal = self.data["proposals"][0]
        proposal["ids"] = ["p1", "p5"]
        self.data.update(mode="baseline", scans=[self.start])
        score = review(self.data)["ratings"][0]
        self.assertEqual(score["score"], 68)
        self.assertIsNone(score["timing"])
        proposal["veto"] = True
        self.assertEqual(review(self.data)["retained_proposal_numbers"], [])
        proposal.update(veto=False, evidence=2, verified_context=True, importance=5)
        self.assertFalse(review(self.data)["ratings"][0]["eligible"])

    def test_reviewer_must_cite_selected_candidates(self):
        for patch in [{"ids": ["p4"]}, {"company": "other"}, {"ids": ["p1", "p1"]},
                      {"alternative": " "}, {"importance": True}, {"evidence": 6}]:
            data = deepcopy(self.data)
            data["proposals"][0].update(patch)
            with self.assertRaises(ValueError):
                review(data)

    def test_per_company_title_limit_and_rotation(self):
        jobs = [{**self.start["jobs"][0], "id": f"j{i:02}", "title": f"Design role {i}"}
                for i in range(16)]
        jobs.append({**jobs[0], "id": "other-location", "location": "District B"})
        board = Board("firm-a")
        board.ingest({**self.start, "reported": len(jobs), "jobs": jobs})
        a = board.shortlist(True, 0)
        b = board.shortlist(True, 2)
        self.assertEqual(len(a), 14)
        self.assertEqual(len(set(a) & set(b)), 12)
        self.assertEqual(priority(a["j00"]), 1)
        self.assertNotIn("other-location", a)

    def test_company_and_source_id_form_the_record_key(self):
        second = {**self.start, "company": "firm-b"}
        data = {**self.data, "mode": "baseline", "scans": [self.start, second], "proposals": []}
        result = review(data)
        self.assertEqual(result["event_counts"], {"baseline": 10})
        self.assertEqual(result["shortlists"]["firm-a"], result["shortlists"]["firm-b"])
