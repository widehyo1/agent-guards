import json
import os
import pathlib
import subprocess
import sys
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[1] / "hooks/stop-japanese.py"


class StopJapaneseTest(unittest.TestCase):
    def check(self, message, blocked, cwd=None, env=None):
        proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"last_assistant_message": message, "cwd": cwd}), text=True, capture_output=True, check=True, env=env)
        self.assertEqual(json.loads(proc.stdout).get("decision") == "block", blocked)

    def test_japanese(self):
        for text in ("혼합 문장입니다、テスト", "ひらがな", "ｶﾀｶﾅ", "𛀀"):
            with self.subTest(text=text):
                self.check(text, True)

    def test_non_japanese(self):
        for text in ("한국어와 English, 漢字。", "", None):
            with self.subTest(text=text):
                self.check(text, False)

    def test_directory_exceptions(self):
        root = pathlib.Path.home() / "gitclone" / "nihongo"
        env = dict(os.environ, JAPANESE_GUARD_EXEMPT_DIRS=str(root))
        self.check("かな", False, str(root), env)
        self.check("かな", False, str(root / "subdir"), env)
        self.check("かな", True, str(root) + "-other", env)
        self.check("かな", True, None, env)
        self.check("かな", True, "relative/path", env)
        self.check("かな", True, str(root), dict(env, JAPANESE_GUARD_EXEMPT_DIRS=""))


if __name__ == "__main__":
    unittest.main()
