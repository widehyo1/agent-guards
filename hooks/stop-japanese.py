#!/usr/bin/env python3
"""Stop: 마지막 응답의 가나를 찾아 수정하도록 요청한다."""
import json
import os
from pathlib import Path
import re
import sys

# 한자는 한국어·중국어와 공유되므로 가나로 판정한다. 반각과 확장 가나 포함.
KANA = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff\uff66-\uff9f\U0001aff0-\U0001afff\U0001b000-\U0001b16f]")


def exempt(cwd):
    if not isinstance(cwd, str) or not cwd or not os.path.isabs(cwd):
        return False
    default = str(Path.home() / "gitclone" / "nihongo")
    directories = os.environ.get("JAPANESE_GUARD_EXEMPT_DIRS", default).split(os.pathsep)
    current = Path(cwd).resolve()
    for directory in directories:
        if directory:
            path = Path(directory).expanduser()
            if path.is_absolute() and current.is_relative_to(path.resolve()):
                return True
    return False


def main():
    data = json.load(sys.stdin)
    message = data.get("last_assistant_message")
    if not exempt(data.get("cwd")) and isinstance(message, str) and KANA.search(message):
        print(json.dumps({"decision": "block", "reason": "응답에 일본어 가나가 있습니다. 사용자 요청에 맞게 한국어로 고쳐 다시 답하세요."}, ensure_ascii=False))
    else:
        print("{}")


if __name__ == "__main__":
    main()
