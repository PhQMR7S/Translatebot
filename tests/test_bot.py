import unittest

from bot import QuranBot, Surah


class QuranBotTests(unittest.TestCase):
    def test_surah_keyboard_contains_navigation(self):
        bot = QuranBot("token", None)
        bot.surahs = [Surah(1, "الفاتحة", "Al-Fatihah", 7)]
        keyboard = bot.surah_keyboard(0)
        self.assertEqual(keyboard["inline_keyboard"][0][0]["callback_data"], "surah:1:1")
        self.assertEqual(keyboard["inline_keyboard"][-1][0]["callback_data"], "home")

    def test_surah_is_immutable_data(self):
        surah = Surah(2, "البقرة", "Al-Baqarah", 286)
        self.assertEqual((surah.number, surah.ayahs), (2, 286))


if __name__ == "__main__":
    unittest.main()
