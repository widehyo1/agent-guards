"""deny-bash.py 시험. hook을 실제와 같이 별도 프로세스로 띄우고 PreToolUse 입력을 stdin으로 준다.

DENY의 명령은 지적 장부의 발생 기록에서, ALLOW의 명령은 평소 실행 기록(xr)의 흔한 모양에서 가져왔다.
"""
import json
import os
import subprocess
import unittest

HOOK = os.environ.get("GUARD_HOOK") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "deny-bash.py")

DENY = [
    # #15 제자리 치환
    ("inplace", "sed -i '' 's/foo/bar/' src/app.py"),
    ("inplace", "sed -i.bak -e 's/a/b/' file.txt"),
    ("inplace", "cd repo && sed -E -i '' 's/left=.*/left=x/' statusline.sh"),
    ("inplace", "sed --in-place 's/a/b/' file.txt"),
    ("inplace", "find . -name '*.py' | xargs sed -i '' 's/a/b/'"),
    ("inplace", "perl -pi -e 's/left=.*/left=\"x\"/' ~/.claude/statusline.sh"),
    ("inplace", "perl -0pi -e 's/a/b/g' file.txt"),
    ("inplace", "perl -i.bak -pe 's/a/b/' file.txt"),
    ("inplace", "python3 -c 'import sys\nfor p in sys.argv[1:]: open(p,\"w\").write(s:=open(p).read())' a.ts"),
    # 이유 없는 우회 주석은 통과하지 못한다
    ("inplace", "sed -i '' 's/a/b/' f.txt # guard-ok:inplace"),
    # 다른 규칙의 우회 주석은 통하지 않는다
    ("inplace", "sed -i '' 's/a/b/' f.txt # guard-ok:interactive 묶음 치환"),
    # #17 대화형
    ("interactive", "select-claude-session"),
    ("interactive", "cd ~ && select-codex-session"),
    ("interactive", "select-agy-session"),
    ("interactive", "select-agy-session replay /tmp/x.jsonl"),
    ("interactive", "select-agy-session replay --help /tmp/x.jsonl"),
    ("interactive", "just -g"),
    ("interactive", "just -g 2>&1"),
    # pipemask: 종료 코드가 의미 있는 앞 명령을 자르기 명령에 넘김(xr 가려진 실패)
    ("pipemask", "pytest -q | tail -3"),
    ("pipemask", "python3 -I scripts/x.py 2>&1 | head -50"),
    ("pipemask", "cd repo && make test 2>&1 | tail -20"),
    ("pipemask", "ENV=1 ./deploy.sh run abc | tail"),
    ("pipemask", "run-long --limit 60 -- pytest | grep FAILED"),
    ("interactive", "JUST_CHOOSER=cat just -g --choose"),
    ("interactive", "just --chooser cat --choose"),
    ("interactive", "xj tail latest"),
    ("interactive", "xj"),
    ("interactive", "xj shell"),
    ("interactive", "ls | fzf"),
    ("interactive", "fzf --height 40%"),
    # merge: PR·MR 병합은 에이전트가 하지 않는다(장부: 다른 담당의 저장소 MR을 확인 없이 병합)
    ("merge", "glab mr merge 432 -R moe/nia-collect-server --yes"),
    ("merge", "cd repo && glab api x 2>/dev/null; glab mr merge 432 --yes 2>&1"),
    ("merge", "glab mr accept 5"),
    ("merge", "glab -R group/repo mr merge 7 --squash"),
    ("merge", "/opt/homebrew/bin/glab mr merge 7"),
    ("merge", "gh pr merge 12 --squash"),
    ("merge", "gh pr merge --auto 12"),
    ("merge", "gh -R owner/repo pr merge 12"),
    ("merge", "glab api -X PUT projects/1/merge_requests/5/merge"),
    ("merge", "glab api --method PUT 'projects/moe%2Frepo/merge_requests/5/merge'"),
    ("merge", "gh api -X PUT repos/o/r/pulls/5/merge"),
    ("merge", "curl -X PUT -H 'PRIVATE-TOKEN: x' 'https://git.example/api/v4/projects/1/merge_requests/5/merge'"),
    # 우회 주석으로도 통과하지 않는다. 병합은 사람이 한다
    ("merge", "glab mr merge 432 --yes # guard-ok:merge 사용자가 병합하라고 했다"),
    ("merge", "gh pr merge 12 # guard-ok:merge 사용자 요청"),
    # #17·#33 DB CLI 대화형 실행 및 타임아웃 미보장
    ("interactive", "psql -U postgres -d mydb"),
    ("interactive", "source /Users/widehyo/env/rc.nia-dev-refine-pg && psql -X"),
    ("interactive", "psql -X -U postgres | gzip > out.gz"),
    ("interactive", "docker exec -i nia-ocr-local-postgres psql -X -U nia_local -d refine_sample"),
    ("dbtimeout", "psql -U postgres -d mydb -c 'SELECT 1'"),
    ("dbtimeout", "docker exec -i nia-ocr-local-postgres psql -X -U nia_local -d refine_sample -c 'SELECT 1'"),
    ("dbtimeout", "source /Users/widehyo/env/rc.nia-dev-refine-pg && psql -X -c \"SET statement_timeout = '0'; SELECT 1\""),
    ("dbtimeout", "PGOPTIONS='' source /Users/widehyo/env/rc.nia-dev-refine-pg && psql -X -c 'SELECT 1'"),
    ("dbtimeout", "PGOPTIONS='-c idle_in_transaction_session_timeout=0' psql -U postgres -c 'SELECT 1'"),
    # #35 세션 원문 JSONL 직접 스캔 차단
    ("sessraw", "rg -n '계측|timing|로그' /Users/widehyo/.gemini/antigravity-cli/brain/f3541620-38e3-49d1-82f7-6d3687530466/.system_generated/logs/transcript.jsonl | tail -n 80"),
    ("sessraw", "cat ~/.gemini/gemini-app-takeout/brain/abc/.system_generated/logs/transcript_full.jsonl"),
    ("sessraw", "grep -n 'error' ~/.claude/projects/-Users-widehyo-repo/abc123.jsonl"),
    ("sessraw", "jq -r '.type' ~/.codex/sessions/2026/12/15/rollout-abc.jsonl"),
]

ALLOW = [
    "sed -n 14,25p tests/unit/test_font_substitution_core.py",
    "sed -n '1,20p' file | sed 's/-i/x/'",
    "sed -e 's/ -i / x /' file.txt",
    "grep -rn -i 'sed' docs",
    "grep -i sedan cars.txt",
    "perl -e 'print 1'",
    "perl -ne 'print if /x/' file",
    "perl -Mstrict -e 'print 1'",
    "perl -I lib script.pl",
    "python3 -c 'p=\"a\"; s=open(p).read(); open(p,\"w\").write(s.replace(\"a\",\"b\"))'",
    "python3 -c 'open(\"out.txt\",\"w\").write(open(\"in.txt\").read())'",
    "echo 'sed -i 는 쓰지 않는다'",
    "git commit -m \"sed -i 를 막는 hook 추가\"",
    "sed -i '' 's/a/b/' f.txt # guard-ok:inplace 생성물 200개 일괄 치환, 결과는 git diff로 확인",
    "select-claude-session index",
    "select-codex-session index && sqlite3 ~/codex-session-info.sqlite3 'select 1'",
    "select-agy-session index",
    "select-agy-session import-takeout",
    "select-agy-session import-takeout --help",
    "select-agy-session --help",
    "select-agy-session replay --help",
    "select-codex-session replay -h",
    "just -g artifact share a.md",
    "just -g --list --list-submodules",
    "just --list",
    "just check",
    "xj recent 12",
    "xj log latest 50",
    "xj sql \"select 1\"",
    "xj tail latest # guard-ok:interactive 사용자가 따라 보기를 요청",
    "ls | fzf --filter foo",
    "ls | fzf -f foo",
    "which fzf",
    "cat notes-about-xj.md",
    # pipemask 통과: pipefail이 있거나, 종료 코드가 의미 없는 앞 명령이거나, 파이프가 아니다
    "set -o pipefail; pytest -q | tail -3",
    "pytest -q | tee log.txt",
    # 감싸는 래퍼(timeout·ssh)는 종료 코드 규칙 대상이 아니다
    "timeout 40 ssh -o BatchMode=yes host 'cat x' | tail -5",
    "ssh host 'uptime' | head -1",
    # just는 조회 레시피가 대부분이라 종료 코드 규칙 대상에서 뺐다(기록 93건 중 가려진 실패 6건)
    "just check | tail -40",
    "just sql \"select 1\" | tail -6",
    "pytest -q || true",
    "pytest -q; echo $?",
    "ls -la | head",
    "echo hi | head -1",
    "cat f.txt | tail -3",
    "git log --oneline | head -5",
    "xj recent 12 | head -5",
    "python3 -c 'print(1)' | wc -l",
    "pytest -q | tail -3 # guard-ok:pipemask 로그 끝 20줄만 보면 된다, 종료 코드는 별도 확인",
    "echo 'pytest -q | tail -3'",
    # merge 통과: 조회·생성·댓글·닫기와 로컬 git merge, 글자로만 나오는 경우
    "glab mr view 432 -R moe/nia-collect-server",
    "glab mr list --search merge",
    "glab mr create --source-branch feat/x --target-branch develop --title 't' --yes",
    "glab mr note 425 -m 'merge는 담당자가 한다'",
    "glab mr close 425",
    "glab mr update 432 --title 'merge 전 확인'",
    "glab api projects/1/merge_requests/5",
    "glab api 'projects/1/merge_requests/5/changes'",
    "gh pr view 3",
    "gh pr create --title 'merge queue'",
    "gh pr list --search merge",
    "git merge --no-edit origin/develop",
    "git log --merges --oneline",
    "echo 'glab mr merge 432'",
    "git commit -m \"glab mr merge 를 막는 hook 추가\"",
    "grep -rn 'gh pr merge' docs",
    # #33 DB CLI 통과: 정보 옵션, rc.*-pg 사용, 타임아웃 명시, 파이프/heredoc 입력, 단순 문자열
    "psql --version",
    "psql --help",
    "source /Users/widehyo/env/rc.nia-dev-refine-pg && psql -X -v ON_ERROR_STOP=1 -c 'SELECT 1'",
    ". /Users/widehyo/env/rc.nia-dev-pg && psql -X -f scripts/sql/check.sql",
    "PGOPTIONS='-c statement_timeout=30s -c idle_in_transaction_session_timeout=30s' psql -U postgres -d mydb -c 'SELECT 1'",
    "docker exec -i nia-ocr-local-postgres psql -X -U nia_local -d refine_sample -c \"SET statement_timeout='30s'; SELECT 1\"",
    "cat query.sql | PGOPTIONS='-c statement_timeout=60s' psql -X -U postgres",
    "psql -X -q <<'SQL' | gzip -1 > out.gz\nSET statement_timeout = '60s';\nSELECT 1;\nSQL",
    "psql -U postgres -d mydb -c 'VACUUM FULL' # guard-ok:dbtimeout 의도적 장기 유지보수 작업",
    "echo 'psql -U postgres'",
    "which psql",
    # #35 세션 조회 통과: just -g sess 사용, 일반 워크스페이스 jsonl 검색, 단순 문자열, 우회 주석
    "SESS_NO_INDEX=1 just -g sess msgs f3541620 agy",
    'SESS_NO_INDEX=1 just -g sess find "" gemini-app',
    "rg -n 'timing' data/samples/body-images.jsonl",
    "echo 'rg foo ~/.gemini/antigravity-cli/brain/abc/.system_generated/logs/transcript.jsonl'",
    "rg -n 'read_file' ~/.gemini/antigravity-cli/brain/abc/.system_generated/logs/transcript.jsonl # guard-ok:sessraw 비-셸 도구 호출 원문 확인",
    "",
]


def run(command, tool="Bash"):
    payload = {"tool_name": tool, "tool_input": {"command": command}}
    return subprocess.run([HOOK], input=json.dumps(payload), capture_output=True, text=True, timeout=10)


class DenyBash(unittest.TestCase):
    def test_deny(self):
        for rule, command in DENY:
            with self.subTest(command=command):
                result = run(command)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(f"[agent-guards:{rule}]", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_allow(self):
        for command in ALLOW:
            with self.subTest(command=command):
                result = run(command)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout + result.stderr, "")

    def test_malformed_input_passes(self):
        for raw in ("", "not json", "{}", '{"tool_input": {"command": 3}}'):
            with self.subTest(raw=raw):
                result = subprocess.run([HOOK], input=raw, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
