import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CodexInstall(unittest.TestCase):
    def test_install_preserves_other_hooks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="guard codex ") as tmp:
            home = Path(tmp)
            config = home / "codex" / "hooks.json"
            config.parent.mkdir()
            original = {"description": "keep", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo keep"}]}]}}
            config.write_text(json.dumps(original))
            env = dict(os.environ, CODEX_HOME=str(config.parent), GUARD_HOOK_DST=str(home / "hooks" / "deny-bash.py"))
            cmd = ["python3", str(ROOT / "scripts" / "codex_install.py")]
            subprocess.run(cmd, env=env, check=True, capture_output=True)
            installed = json.loads(config.read_text())
            self.assertEqual(installed["hooks"]["PreToolUse"][0], original["hooks"]["PreToolUse"][0])
            self.assertEqual(installed["description"], "keep")
            self.assertTrue((home / "hooks" / "deny-bash.py").is_file())
            self.assertTrue((config.parent / "hooks" / "stop-japanese.py").is_file())
            self.assertEqual(len(installed["hooks"]["Stop"]), 1)
            before = config.read_bytes()
            subprocess.run(cmd, env=env, check=True, capture_output=True)
            self.assertEqual(config.read_bytes(), before)
            self.assertTrue(list(config.parent.glob("hooks.json.bak-*")))

    def test_invalid_config_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "hooks.json"
            config.write_text('{"hooks": []}')
            env = dict(os.environ, CODEX_HOME=tmp, GUARD_HOOK_DST=str(Path(tmp) / "deny-bash.py"))
            result = subprocess.run(["python3", str(ROOT / "scripts" / "codex_install.py")], env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(config.read_text(), '{"hooks": []}')


if __name__ == "__main__":
    unittest.main()
