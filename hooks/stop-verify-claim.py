#!/usr/bin/env python3
"""Stop hook(경고 전용): 이번 턴에서 '확인·반영·완료' 주장을 했는데 셸 명령을 한 번도 실행하지 않았으면 경고한다.

장부 패턴 #1 proxy-check, #9 report-without-checking-state 대응. 차단하지 않는다(항상 종료 코드 0).
출력은 systemMessage(사용자에게 보임)뿐이다. 오탐이 있으면 CLAIM_RE 또는 턴 판정만 고친다.

사용(hook): stdin으로 Stop 입력 JSON을 받는다.
시험: python3 -I tests/test_stop_verify_claim.py
"""
import json
import re
import sys

# 주장 표현: 상태가 바뀌었거나 확인했다는 말. 짧은 키워드라 오탐이 있을 수 있다(경고만 한다).
CLAIM_RE = re.compile(
    r"반영(했|됨|됐)|완료(했|됨|됐)|확인(했|됨|됐)|통과(했|함|했다)|적용(했|됨|됐)|배포(했|됨|됐)|"
    r"고쳤|수정했|검증(했|됨|됐)|정상(입니다|이다|으로)|설치(했|됨|됐)|"
    r"\b(done|fixed|verified|deployed|passed|applied)\b",
    re.IGNORECASE,
)
# 셸로 실제 상태를 본 호출. 이름이 Bash인 도구 호출만 근거로 센다.
EVIDENCE_TOOLS = {"Bash"}


def text_of(message):
    content = message.get("content")
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def is_real_user_prompt(entry):
    """tool_result만 담긴 user 메시지는 사용자 입력이 아니다."""
    if entry.get("type") != "user":
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return any(isinstance(b, dict) and b.get("type") == "text" for b in content or [])


def this_turn(entries):
    """마지막 실제 사용자 입력 뒤의 엔트리들."""
    last = -1
    for i, e in enumerate(entries):
        if is_real_user_prompt(e):
            last = i
    return entries[last + 1:]


def judge(entries):
    """(경고 문구 또는 None). 순수 함수: 입력이 같으면 결과가 같다."""
    turn = this_turn(entries)
    assistant = [e for e in turn if e.get("type") == "assistant"]
    if not assistant:
        return None
    final = text_of(assistant[-1].get("message") or {})
    m = CLAIM_RE.search(final)
    if not m:
        return None
    used = {b.get("name") for e in assistant for b in (e.get("message") or {}).get("content") or []
            if isinstance(b, dict) and b.get("type") == "tool_use"}
    if used & EVIDENCE_TOOLS:
        return None
    return (f"[경고] 이번 턴에서 '{m.group(0)}'라고 말했지만 셸 명령으로 확인한 기록이 없다. "
            "대상의 실제 상태를 명령 출력으로 확인한 뒤 보고한다(예: record-feedback status, xj ps).")


def load_entries(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("stop_hook_active"):
            return 0  # 경고 때문에 생긴 재진입은 무시한다
        warning = judge(load_entries(data["transcript_path"]))
        if warning:
            print(json.dumps({"systemMessage": warning}, ensure_ascii=False))
    except Exception:  # 훅 문제로 세션 종료를 막지 않는다
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
