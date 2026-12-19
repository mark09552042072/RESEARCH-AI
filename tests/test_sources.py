import unittest

from sources import _abstract_from_index, clean_markup


class SourceParsingTests(unittest.TestCase):
    def test_reconstructs_openalex_abstract_in_order(self):
        index = {"hello": [0], "world": [1], "again": [2]}
        self.assertEqual(_abstract_from_index(index), "hello world again")

    def test_cleans_crossref_abstract_markup(self):
        self.assertEqual(clean_markup("<jats:p>A <i>useful</i> abstract.</jats:p>"),
                         "A useful abstract.")


if __name__ == "__main__":
    unittest.main()
