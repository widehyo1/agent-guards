import json
import shlex
import sys

path, dst = sys.argv[1:]
with open(path) as f:
    doc = json.load(f)
for group in doc.get("hooks", {}).get("PreToolUse", []):
    if group.get("matcher") != "Bash":
        continue
    for hook in group.get("hooks", []):
        if hook.get("type") == "command" and hook.get("command") == shlex.quote(dst):
            print("Codex Bash guard 등록됨 (신뢰 상태는 /hooks에서 확인)")
            sys.exit(0)
sys.exit("Codex Bash guard 미등록")
