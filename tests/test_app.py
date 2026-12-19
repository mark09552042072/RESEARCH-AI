import os
import unittest
from unittest.mock import patch

import app


class ApiResponseTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_status_reports_configuration_without_exposing_credentials(self):
        status, body = app.api_response("/api/status")

        self.assertEqual(status, 200)
        self.assertEqual(body, {
            "ready": False,
            "groq_configured": False,
            "gemini_configured": False,
            "cloudflare_configured": False,
        })

    def test_invalid_claim_is_rejected(self):
        status, body = app.api_response("/api/check", {"claim": " "})

        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_chat_rejects_empty_prompt(self):
        status, body = app.api_response("/api/chat", {"prompt": " "})

        self.assertEqual(status, 400)
        self.assertIn("error", body)

    @patch("app.providers.chat", return_value={"intent": "summary", "answer": "A grounded summary.", "evidence": [], "warnings": [], "providers": [], "references": []})
    @patch("app.providers.status", return_value={"ready": True})
    @patch("app.sources.paper_from_user_text")
    def test_chat_uses_supplied_paper_and_reports_progress(self, paper_from_text, _status, chat):
        paper_from_text.return_value = {"id": "S1", "text": "Source text"}
        stages = []

        status, result = app.api_chat({
            "prompt": "Summarize this paper",
            "paper_text": "Paper content",
            "source_title": "A study",
            "conversation": [{"role": "user", "content": "Earlier question"}],
        }, client_ip="test-chat", progress=stages.append)

        self.assertEqual(status, 200)
        self.assertEqual(result["intent"], "summary")
        paper_from_text.assert_called_once()
        chat.assert_called_once()
        self.assertTrue(any("Extracting text" in stage for stage in stages))

    def test_chat_rejects_oversized_paper(self):
        status, body = app.api_response("/api/chat", {
            "prompt": "Summarize this",
            "paper_text": "x" * (app.MAX_PAPER_CHARS + 1),
        }, client_ip="oversized")

        self.assertEqual(status, 400)
        self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
