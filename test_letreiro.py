import json
import tempfile
import unittest
from pathlib import Path

import letreiro

SRT = """1
00:00:01,000 --> 00:00:03,000
<i>Olha como fazer</i> legenda animada

2
00:00:03,000 --> 00:00:04,500
em segundos
"""


class LetreiroTest(unittest.TestCase):
    def test_srt_words_cover_the_whole_interval(self):
        phrases = letreiro.parse_srt(SRT)
        self.assertEqual([w.text for w in phrases[0]],
                         ["Olha", "como", "fazer", "legenda", "animada"])
        self.assertAlmostEqual(phrases[0][0].start, 1.0)
        self.assertAlmostEqual(phrases[0][-1].end, 3.0)

    def test_whisperx_uses_word_times_when_present(self):
        data = {"segments": [{"start": 0, "end": 2, "text": "oi gente", "words": [
            {"word": "oi", "start": 0.1, "end": 0.4},
            {"word": "gente", "start": 0.5, "end": 1.9}]}]}
        words = letreiro.parse_whisperx(json.dumps(data))[0]
        self.assertEqual((words[1].start, words[1].end), (0.5, 1.9))

    def test_whisperx_without_word_times_is_spread(self):
        data = {"segments": [{"start": 0, "end": 2, "text": " oi gente "}]}
        words = letreiro.parse_whisperx(json.dumps(data))[0]
        self.assertEqual(len(words), 2)
        self.assertAlmostEqual(words[-1].end, 2.0)

    def test_groups_do_not_cross_phrases(self):
        groups = letreiro.group_words(letreiro.parse_srt(SRT), 3)
        self.assertEqual([len(g) for g in groups], [3, 2, 2])

    def test_time_and_color(self):
        self.assertEqual(letreiro.ass_time(3661.239), "1:01:01.24")
        self.assertEqual(letreiro.ass_color("#FFD400"), "&H00D4FF&")
        with self.assertRaises(ValueError):
            letreiro.ass_color("amarelo")

    def test_one_event_per_word_and_text_is_escaped(self):
        phrases = [[letreiro.Word("{\\x}", 0, 1), letreiro.Word("fim", 1, 2)]]
        ass = letreiro.build_ass(phrases, uppercase=False)
        self.assertEqual(ass.count("Dialogue:"), 2)
        self.assertIn("(/x)", ass)

    def test_cli_never_overwrites_the_input(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.srt"
            source.write_text(SRT, encoding="utf-8")
            self.assertEqual(letreiro.main([str(source), "-o", str(source)]), 1)
            self.assertEqual(source.read_text(encoding="utf-8"), SRT)
            self.assertEqual(letreiro.main([str(source)]), 0)
            self.assertTrue(source.with_suffix(".ass").is_file())


if __name__ == "__main__":
    unittest.main()
