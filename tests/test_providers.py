import os
import unittest
from unittest.mock import patch

import providers


class ProviderPipelineTests(unittest.TestCase):
    def setUp(self):
        self.papers = [{
            "id": "S1",
            "source": "OpenAlex",
            "title": "Sample study",
            "text": "The treatment reduced symptoms in this study.",
            "url": "https://example.org/study",
            "doi": "",
            "citation": "Sample study (2025)",
        }]
        self.assessment = {
            "verdict": "SUPPORTED",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment reduced symptoms",
                "relation": "supports",
            }],
        }

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GROQ_API_KEY": "test"}, clear=True)
    @patch("providers._gemini")
    @patch("providers._groq")
    def test_gemini_assessment_uses_verified_quotes_and_server_references(self, groq, gemini):
        groq.return_value = {"evidence": []}
        gemini.return_value = self.assessment

        result = providers.check_claim("The treatment works", self.papers)

        self.assertEqual(result["verdict"], "SUPPORTED")
        self.assertEqual(result["evidence"][0]["quote"], self.assessment["evidence"][0]["quote"])
        self.assertEqual(result["evidence"][0]["citation"], "Sample study (2025)")
        self.assertEqual(result["providers"], ["Groq evidence organizer", "Google Gemini"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GROQ_API_KEY": "test"}, clear=True)
    @patch("providers._gemini", side_effect=RuntimeError("unavailable"))
    @patch("providers._groq")
    def test_groq_fallback_is_reported(self, groq, _gemini):
        groq.side_effect = [{"evidence": []}, self.assessment]

        result = providers.check_claim("The treatment works", self.papers)

        self.assertEqual(result["verdict"], "SUPPORTED")
        self.assertIn("Groq assessment fallback", result["providers"])
        self.assertTrue(any("fallback" in item for item in result["warnings"]))

    @patch.dict(os.environ, {
        "GEMINI_API_KEY": "test",
        "GROQ_API_KEY": "test",
        "CLOUDFLARE_API_TOKEN": "test",
        "CLOUDFLARE_ACCOUNT_ID": "test",
    }, clear=True)
    @patch("providers._cloudflare", return_value={"verdict": "REFUTED", "evidence": []})
    @patch("providers._gemini")
    @patch("providers._groq")
    def test_cloudflare_tampering_keeps_verified_result(self, groq, gemini, _cloudflare):
        groq.return_value = {"evidence": []}
        gemini.return_value = self.assessment

        result = providers.check_claim("The treatment works", self.papers)

        self.assertEqual(result["verdict"], "SUPPORTED")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertNotIn("Cloudflare Workers AI formatting", result["providers"])
        self.assertTrue(any("Cloudflare" in item for item in result["warnings"]))

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GROQ_API_KEY": "test"}, clear=True)
    @patch("providers._gemini")
    @patch("providers._groq")
    def test_chat_returns_requested_summary_with_verified_quote(self, groq, gemini):
        groq.return_value = {"evidence": []}
        gemini.return_value = {
            "intent": "summary",
            "answer": "The treatment reduced symptoms.",
            "evidence": [{
                "source_id": "S1",
                "quote": "The treatment reduced symptoms",
                "relation": "supports",
            }],
        }
        stages = []

        result = providers.chat("Summarize this paper", self.papers, progress=stages.append)

        self.assertEqual(result["intent"], "summary")
        self.assertEqual(result["answer"], "The treatment reduced symptoms.")
        self.assertEqual(result["evidence"][0]["quote"], "The treatment reduced symptoms")
        self.assertTrue(any("Checking quotations" in stage for stage in stages))


if __name__ == "__main__":
    unittest.main()
