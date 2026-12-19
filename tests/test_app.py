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


if __name__ == "__main__":
    unittest.main()
