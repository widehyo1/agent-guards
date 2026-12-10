"""stop-verify-claim.py 판정 시험(합성 transcript). 실행: python3 -I tests/test_stop_verify_claim.py"""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "hooks" / "stop-verify-claim.py"
loader = importlib.machinery.SourceFileLoader("svc", str(SRC))
spec = importlib.util.spec_from_loader("svc", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_result():
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}}


def assistant(text=None, tools=()):
    content = [{"type": "text", "text": text}] if text else []
    content += [{"type": "tool_use", "name": n, "input": {}} for n in tools]
    return {"type": "assistant", "message": {"role": "assistant", "content": content}}


class Judge(unittest.TestCase):
    def test_claim_without_any_check_warns(self):
        self.assertIsNotNone(mod.judge([user("고쳐줘"), assistant("수정했고 반영됐습니다.", tools=["Edit"])]))

    def test_claim_after_bash_check_is_silent(self):
        entries = [user("확인해줘"), assistant(tools=["Bash"]), tool_result(), assistant("확인했고 정상입니다.")]
        self.assertIsNone(mod.judge(entries))

    def test_no_claim_is_silent(self):
        self.assertIsNone(mod.judge([user("질문"), assistant("조사 결과는 아래와 같습니다.")]))

    def test_tool_result_does_not_start_a_new_turn(self):
        # Bash가 있었던 이번 턴의 tool_result가 턴 경계로 잘못 잡히면 안 된다
        entries = [user("확인"), assistant(tools=["Bash"]), tool_result(), assistant("완료했습니다.")]
        self.assertIsNone(mod.judge(entries))

    def test_bash_in_earlier_turn_does_not_count(self):
        entries = [user("예전"), assistant(tools=["Bash"]), user("이번"), assistant("검증했습니다.")]
        self.assertIsNotNone(mod.judge(entries))

    def test_english_claim_warns(self):
        self.assertIsNotNone(mod.judge([user("x"), assistant("All checks passed.")]))

    def test_empty_transcript_is_silent(self):
        self.assertIsNone(mod.judge([]))


if __name__ == "__main__":
    unittest.main()
