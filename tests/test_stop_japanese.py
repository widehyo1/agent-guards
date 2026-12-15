import json
import pathlib
import subprocess
import sys
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[1] / "hooks/stop-japanese.py"


class StopJapaneseTest(unittest.TestCase):
    def check(self, message, blocked):
        proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"last_assistant_message": message}), text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(proc.stdout).get("decision") == "block", blocked)

    def test_japanese(self):
        for text in ("혼합 문장입니다、テスト", "ひらがな", "ｶﾀｶﾅ", "𛀀"):
            with self.subTest(text=text):
                self.check(text, True)

    def test_non_japanese(self):
        for text in ("한국어와 English, 漢字。", "", None):
            with self.subTest(text=text):
                self.check(text, False)


if __name__ == "__main__":
    unittest.main()
