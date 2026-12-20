import unittest
from unittest.mock import patch

import sources


class CitationTests(unittest.TestCase):
    def test_citation_uses_only_available_source_metadata(self):
        citation = sources.citation_for({
            "authors": ["A. Author"],
            "year": "2025",
            "title": "A study",
            "doi": "10.1234/example",
            "url": "https://example.org",
        })

        self.assertEqual(
            citation,
            {
                "text": "A. Author. (2025). A study. https://doi.org/10.1234/example",
                "missing": [],
            },
        )

    def test_incomplete_citation_flags_missing_fields_without_filling_them(self):
        citation = sources.citation_for({"authors": [], "year": "", "title": "", "doi": ""})
        self.assertEqual(citation["text"], "")
        self.assertEqual(citation["missing"], ["author(s)", "publication year", "title", "DOI"])

    def test_record_without_title_or_author_is_not_given_fabricated_values(self):
        paper = sources._paper("OpenAlex", "", [], "", "An excerpt")
        self.assertEqual(paper["title"], "")
        self.assertEqual(paper["authors"], [])
        self.assertEqual(paper["citation"]["missing"], ["author(s)", "publication year", "title", "DOI"])


class CatalogSearchTests(unittest.TestCase):
    @patch("sources._json")
    def test_openalex_year_filter_is_requested_and_metadata_is_returned(self, request_json):
        request_json.return_value = {"results": [{
            "display_name": "A real study",
            "publication_year": 2024,
            "doi": "https://doi.org/10.1000/example",
            "abstract_inverted_index": {"A": [0], "result": [1]},
            "authorships": [{"author": {"display_name": "First Author"}}],
            "type": "article",
            "primary_location": {"landing_page_url": "https://journals.example/paper"},
        }]}

        papers = sources.search_openalex("real study", year="2024")

        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["title"], "A real study")
        self.assertEqual(papers[0]["authors"], ["First Author"])
        self.assertEqual(papers[0]["abstract"], "A result")
        self.assertEqual(papers[0]["doi"], "10.1000/example")
        self.assertIn("publication_year%3A2024", request_json.call_args.args[0])

    @patch("sources._json")
    def test_crossref_abstract_markup_is_reduced_to_plain_text(self, request_json):
        request_json.return_value = {"message": {"items": [{
            "title": ["Metadata only"],
            "author": [{"family": "Person", "given": "Casey"}],
            "published-online": {"date-parts": [[2023]]},
            "abstract": "<jats:p>A <jats:italic>useful</jats:italic> abstract.</jats:p>",
            "DOI": "10.1000/record",
            "URL": "https://doi.org/10.1000/record",
            "type": "journal-article",
        }]}}

        papers = sources.search_crossref("metadata only", year="2023")

        self.assertEqual(papers[0]["abstract"], "A useful abstract.")
        self.assertEqual(papers[0]["authors"], ["Person Casey"])
        self.assertEqual(papers[0]["year"], "2023")
        self.assertEqual(papers[0]["type"], "journal-article")
        self.assertIn("from-pub-date%3A2023", request_json.call_args.args[0])

    def test_arxiv_query_uses_plain_keywords_and_requested_year(self):
        query = sources._arxiv_query('climate OR title:"new discovery"', "2022")
        self.assertIn("submittedDate:[202201010000 TO 202212312359]", query)
        self.assertNotIn("title:", query)
        self.assertNotIn('"', query)

    @patch("sources.search_arxiv", return_value=[])
    @patch("sources.search_crossref", return_value=[])
    @patch("sources.search_openalex", return_value=[])
    def test_search_all_calls_only_selected_source_with_year(self, openalex, crossref, arxiv):
        papers, warnings = sources.search_all("memory", year="2021", source="Crossref")

        self.assertEqual(papers, [])
        self.assertEqual(warnings, [])
        crossref.assert_called_once_with("memory", "2021")
        openalex.assert_not_called()
        arxiv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
