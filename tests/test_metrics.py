"""Hand-checkable CER/WER examples.  Run: python3 -m unittest discover -s tests -v"""

import unittest

from ocr253.metrics import edit_distance, normalize_text, score


class TestNormalization(unittest.TestCase):
    def test_whitespace_collapsed_case_and_punctuation_kept(self):
        self.assertEqual(normalize_text("  The\tcat\n\nsat.\f"), "The cat sat.")
        self.assertEqual(normalize_text("Hello, World!"), "Hello, World!")

    def test_nfkc(self):
        # U+FB01 ligature "fi", NBSP, fullwidth A
        self.assertEqual(normalize_text("ﬁne Ａ"), "fine A")


class TestEditDistance(unittest.TestCase):
    def test_classic(self):
        self.assertEqual(edit_distance("kitten", "sitting"), 3)
        self.assertEqual(edit_distance("", "abc"), 3)
        self.assertEqual(edit_distance("abc", ""), 3)
        self.assertEqual(edit_distance(["a", "b"], ["a", "c", "b"]), 1)


class TestScore(unittest.TestCase):
    def test_hand_example(self):
        # ref "The cat sat." has 12 chars (T h e _ c a t _ s a t .), 3 words.
        # hyp "The bat sat": c->b substitution + deleted "." = 2 char edits.
        # words: "cat"->"bat", "sat."->"sat" = 2 word edits.
        s = score("The cat sat.", "The  bat\nsat")
        self.assertEqual((s["char_edits"], s["ref_chars"]), (2, 12))
        self.assertAlmostEqual(s["cer"], 2 / 12)
        self.assertEqual((s["word_edits"], s["ref_words"]), (2, 3))
        self.assertAlmostEqual(s["wer"], 2 / 3)

    def test_case_is_an_error(self):
        s = score("Cat", "cat")
        self.assertEqual(s["char_edits"], 1)
        self.assertEqual(s["word_edits"], 1)

    def test_empty_hypothesis(self):
        s = score("ab cd", "")
        self.assertEqual((s["cer"], s["wer"]), (1.0, 1.0))

    def test_insertions_can_exceed_one(self):
        s = score("ab", "ab cd ef")
        self.assertEqual(s["char_edits"], 6)
        self.assertAlmostEqual(s["cer"], 3.0)

    def test_empty_reference_rejected(self):
        with self.assertRaises(ValueError):
            score(" \n ", "x")


if __name__ == "__main__":
    unittest.main()
