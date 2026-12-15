#!/usr/bin/env python3
"""Install the Bash guard and add its Codex hook without replacing other hooks."""
import json
import os
from pathlib import Path
import shlex
import shutil
import tempfile
import time

root = Path(__file__).resolve().parents[1]
codex = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
config = codex / "hooks.json"
dst = Path(os.environ.get("GUARD_HOOK_DST", str(codex / "hooks" / "deny-bash.py")))
stop_dst = codex / "hooks" / "stop-japanese.py"
doc = json.loads(config.read_text()) if config.exists() else {}
if not isinstance(doc, dict) or not isinstance(doc.get("hooks", {}), dict):
    raise SystemExit("hooks.json: expected an object containing a hooks object")
hooks = doc.setdefault("hooks", {})
entries = hooks.setdefault("PreToolUse", [])
if not isinstance(entries, list):
    raise SystemExit("hooks.json: PreToolUse must be an array")
command = shlex.quote(str(dst))
entry = {"matcher": "Bash", "hooks": [{"type": "command", "command": command, "timeout": 5}]}
present = any(isinstance(e, dict) and e.get("matcher") == "Bash" and isinstance(e.get("hooks"), list) and
              any(isinstance(h, dict) and h.get("command") == command for h in e["hooks"])
              for e in entries)
stops = hooks.setdefault("Stop", [])
if not isinstance(stops, list):
    raise SystemExit("hooks.json: Stop must be an array")
stop_command = shlex.quote(str(stop_dst))
stop_present = any(isinstance(e, dict) and isinstance(e.get("hooks"), list) and
                   any(isinstance(h, dict) and h.get("command") == stop_command for h in e["hooks"])
                   for e in stops)
dst.parent.mkdir(parents=True, exist_ok=True)
stop_dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(root / "hooks" / "deny-bash.py", dst)
dst.chmod(0o755)
shutil.copyfile(root / "hooks" / "stop-japanese.py", stop_dst)
stop_dst.chmod(0o755)
if not present or not stop_present:
    if not stop_present:
        stops.append({"hooks": [{"type": "command", "command": stop_command, "timeout": 5}]})
    if not present:
        entries.append(entry)
    codex.mkdir(parents=True, exist_ok=True)
    if config.exists():
        backup = codex / f"hooks.json.bak-agent-guards-{time.time_ns()}"
        shutil.copy2(config, backup)
        print(f"백업: {backup}")
    fd, name = tempfile.mkstemp(prefix=".hooks-agent-guards-", dir=codex)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(name, config)
    finally:
        if os.path.exists(name):
            os.unlink(name)
print(f"Codex guard: {dst}")
print(f"Codex Stop guard: {stop_dst}")
print("Codex /hooks에서 추가된 hook을 검토하고 신뢰 승인해야 실행됩니다.")
