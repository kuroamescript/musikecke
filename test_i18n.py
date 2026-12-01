import unittest

from i18n import TEXTS, language


class I18nTest(unittest.TestCase):
    def test_both_languages_have_the_same_texts(self):
        self.assertEqual(TEXTS["en"].keys(), TEXTS["de"].keys())
        self.assertEqual(len(TEXTS["en"]["tabs"]), len(TEXTS["de"]["tabs"]))

    def test_language_follows_system_and_can_be_forced(self):
        self.assertEqual(language({}, "de_DE"), "de")
        self.assertEqual(language({}, "en_US"), "en")
        self.assertEqual(language({}, "fr_FR"), "en")  # alles außer Deutsch: Englisch
        self.assertEqual(language({"MUSIKECKE_LANG": "en"}, "de_DE"), "en")
        self.assertEqual(language({"MUSIKECKE_LANG": "de"}, "en_US"), "de")


if __name__ == "__main__":
    unittest.main()
