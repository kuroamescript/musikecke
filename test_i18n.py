import unittest

from i18n import TEXTS, language


class I18nTest(unittest.TestCase):
    def test_both_languages_have_the_same_texts(self):
        self.assertEqual(TEXTS["en"].keys(), TEXTS["de"].keys())
        self.assertEqual(len(TEXTS["en"]["tabs"]), len(TEXTS["de"]["tabs"]))

    def test_language_follows_system_and_can_be_forced(self):
        self.assertEqual(language({}, "de_DE"), "de")
        self.assertEqual(language({}, "en_US"), "en")
        self.assertEqual(language({}, "fr_FR"), "en")  # anything but German: English
        self.assertEqual(language({"MUSIKECKE_LANG": "en"}, "de_DE"), "en")
        self.assertEqual(language({"MUSIKECKE_LANG": "de"}, "en_US"), "de")

    def test_switch_updates_texts_in_place(self):
        from PyQt6.QtCore import QCoreApplication
        import i18n
        app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
        lang, before = i18n.Language(), dict(i18n.TEXT)
        other = "en" if lang.code == "de" else "de"
        try:
            lang.set(other)
            self.assertEqual(lang.code, other)
            self.assertEqual(i18n.TEXT, TEXTS[other])  # Python code that imported TEXT sees the switch
            self.assertEqual(lang.texts["play"], TEXTS[other]["play"])
        finally:
            i18n.TEXT.clear()
            i18n.TEXT.update(before)


if __name__ == "__main__":
    unittest.main()
