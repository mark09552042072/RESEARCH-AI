import unittest

from sources import _abstract_from_index, clean_markup, paper_from_user_text


class SourceParsingTests(unittest.TestCase):
    def test_reconstructs_openalex_abstract_in_order(self):
        index = {"hello": [0], "world": [1], "again": [2]}
        self.assertEqual(_abstract_from_index(index), "hello world again")

    def test_cleans_crossref_abstract_markup(self):
        self.assertEqual(clean_markup("<jats:p>A <i>useful</i> abstract.</jats:p>"),
                         "A useful abstract.")

    def test_user_paper_citation_uses_only_provided_metadata(self):
        paper = paper_from_user_text(
            "  Exact   paper text. ",
            title="A Study",
            authors="A. Author",
            year="2025",
            doi="10.1234/example",
        )

        self.assertEqual(paper["text"], "Exact paper text.")
        self.assertEqual(
            paper["citation"],
            "A. Author (2025). A Study. https://doi.org/10.1234/example",
        )
        self.assertEqual(paper["url"], "https://doi.org/10.1234/example")


if __name__ == "__main__":
    unittest.main()
