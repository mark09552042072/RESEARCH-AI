import unittest
from unittest.mock import patch

import app


class SearchApiTests(unittest.TestCase):
    def test_rejects_empty_or_oversized_queries(self):
        for query in (" ", "x" * 301):
            status, body = app.api_response("/api/search", {"query": query})
            self.assertEqual(status, 400)
            self.assertIn("error", body)

    def test_rejects_invalid_filters(self):
        invalid = [
            {"query": "climate", "year": "20x4"},
            {"query": "climate", "source": "Unknown"},
        ]
        for body in invalid:
            status, result = app.api_response("/api/search", body)
            self.assertEqual(status, 400)
            self.assertIn("error", result)

    @patch("app.sources.search_all", return_value=([{"title": "A real record"}], []))
    def test_passes_supported_filters_to_catalog_search(self, search_all):
        status, result = app.api_response(
            "/api/search",
            {"query": "urban gardens", "year": "2024", "source": "Crossref"},
            client_ip="test-search",
        )

        self.assertEqual(status, 200)
        self.assertEqual(result["papers"], [{"title": "A real record"}])
        search_all.assert_called_once_with("urban gardens", year="2024", source="Crossref")

    def test_unknown_api_route_is_not_found(self):
        status, result = app.api_response("/api/chat", {"query": "no AI"})
        self.assertEqual(status, 404)
        self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()
