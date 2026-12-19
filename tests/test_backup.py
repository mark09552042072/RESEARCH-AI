import unittest

import backup


class EvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.sources = [{
            "id": "S1",
            "title": "Sample paper",
            "text": "The treatment reduced symptoms in this study.",
            "citation": "Sample paper (2025)",
            "url": "https://example.org/paper",
        }]

    def test_exact_quote_accepted_and_citation_is_server_generated(self):
        result = backup.verify_evidence({
            "verdict": "SUPPORTED",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment reduced symptoms",
                "relation": "supports",
                "citation": "fake citation",
            }],
        }, self.sources)
        self.assertEqual(result["verdict"], "SUPPORTED")
        self.assertEqual(result["evidence"][0]["citation"], "Sample paper (2025)")

    def test_paraphrase_is_rejected_and_verdict_downgraded(self):
        result = backup.verify_evidence({
            "verdict": "SUPPORTED",
            "evidence": [{
                "source_id": "S1",
                "quote": "The medicine made patients feel better",
                "relation": "supports",
            }],
        }, self.sources)
        self.assertEqual(result["verdict"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(result["evidence"], [])

    def test_verdict_relation_mismatch_is_downgraded(self):
        result = backup.verify_evidence({
            "verdict": "REFUTED",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment reduced symptoms",
                "relation": "supports",
            }],
        }, self.sources)
        self.assertEqual(result["verdict"], "INSUFFICIENT_EVIDENCE")

    def test_final_stage_cannot_remove_or_change_evidence(self):
        original = backup.verify_evidence({
            "verdict": "SUPPORTED",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment reduced symptoms",
                "relation": "supports",
            }],
        }, self.sources)
        with self.assertRaises(ValueError):
            backup.verify_final_stage(original, {
                "verdict": "SUPPORTED",
                "evidence": [],
            }, self.sources)

    def test_chat_answer_requires_a_verified_quote(self):
        result = backup.verify_chat({
            "intent": "answer",
            "answer": "The treatment works.",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment works",
                "relation": "supports",
            }],
        }, self.sources)

        self.assertIn("couldn't verify", result["answer"])
        self.assertEqual(result["evidence"], [])


if __name__ == "__main__":
    unittest.main()
