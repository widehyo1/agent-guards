"""settings.json의 PreToolUse에 hook이 Bash 대상으로 등록돼 있으면 종료 코드 0, 아니면 1.

사용: registered.py <settings.json> <hook 경로>
"""
import json
import os
import re
import sys

settings_path, hook_path = sys.argv[1], sys.argv[2]
want = os.path.realpath(os.path.expanduser(hook_path))
groups = json.load(open(settings_path)).get("hooks", {}).get("PreToolUse", [])
for group in groups:
    matcher = group.get("matcher", "")
    if matcher not in ("", "*") and not re.fullmatch(matcher, "Bash"):
        continue
    for hook in group.get("hooks", []):
        command = hook.get("command", "").strip()
        if os.path.realpath(os.path.expanduser(command)) == want:
            print(f"등록됨: matcher={matcher!r}")
            sys.exit(0)
print(f"등록 안 됨: {settings_path}의 PreToolUse에 {hook_path}가 없다")
sys.exit(1)
