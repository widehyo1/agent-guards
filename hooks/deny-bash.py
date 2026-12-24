#!/usr/bin/python3 -I
"""PreToolUse(Bash): 지적 장부(record-feedback)에서 재발한 실수의 명령 모양을 실행 전에 막는다.

막을 때는 종료 코드 2로 끝내고 이유를 stderr에 쓴다(Claude에게 전달된다). 입력은 바꾸지 않는다.
hook은 최상위 명령 문자열만 본다. 스크립트 파일 안에서 부르는 명령은 보지 못한다.

규칙(장부 패턴 번호):
  inplace      #15  sed -i, perl -i 같은 제자리 치환과, 쓰기 모드로 먼저 연 파일을 다시 읽는 python 한 줄
  interactive  #17  스스로 끝나지 않는 대화형 명령(선택기 TUI, 끝나지 않는 tail)
  pipemask     -    종료 코드가 의미 있는 명령(python·pytest·make·run-long 등)의 출력을 head·tail·cut·grep에 넘기되
                    pipefail을 쓰지 않은 파이프. 앞 명령의 실패가 성공으로 기록된다(xr 가려진 실패)
  merge        #31  PR·MR 병합(`glab mr merge`·`gh pr merge`와 병합 API 호출). 병합은 사람이 한다.
                    이 규칙에는 우회 주석이 없다
  dbtimeout    #33  타임아웃이 보장되지 않는 `psql` 실행(세션 타임아웃 미지정 또는 0으로 비활성화)
  sessraw      #35  세션 원문 JSONL(transcript.jsonl 등)을 `just -g sess` 대신 rg/grep/cat 등으로 직접 스캔

의도한 실행이면 명령에 `# guard-ok:<규칙> <이유>` 주석을 붙인다. 이유가 없으면 통과하지 않는다.
`merge`는 예외다. 주석을 붙여도 통과하지 않는다.
"""
import json
import re
import sys

QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
SEGMENT_SPLIT = re.compile(r"[;|&\n()]+")
ENV_PREFIX = re.compile(r"^(?:\w+=\S*\s+)+")
ALLOW = re.compile(r"#\s*guard-ok:(\w+)[ \t]+\S.{2,}")

# 제자리 편집 옵션: 인자를 받지 않는 짧은 옵션 묶음 끝의 i (sed는 BSD의 -I 포함). -i.bak 꼴도 잡는다.
SED_INPLACE = re.compile(r"(?:^|\s)(?:\S*/)?sed\s(?:.*\s)?(?:-[nEersuzal]*[iI]\S*|--in-place\S*)(?:\s|$)")
PERL_INPLACE = re.compile(r"(?:^|\s)(?:\S*/)?perl\s(?:.*\s)?-[0aclnpsw]*i\S*(?:\s|$)")
# open(p, "w").write(... open(p).read() ...): 쓰기 모드로 열면서 비워진 파일을 읽는다(발생 22).
PY_CLOBBER = re.compile(r"open\(\s*([\w.\[\]]+)\s*,\s*[\"']w[\"']\s*\)\.write\([^\n]*open\(\s*\1\s*[,)]")

INTERACTIVE = [
    (re.compile(r"^(?:\S*/)?select-(?:claude|codex|agy)-session(?!\s+(?:index|--help|-h|--version|-V)(?:\s|$)|\s+replay\s+(?:--help|-h|--version|-V)\s*$|\s+import-takeout(?:\s|$))(?:\s|$)"),
     "select-*-session의 인자 없는 실행과 replay는 TUI다. 조회는 `index` 후 `just -g sess`를 쓴다."),
    (re.compile(r"^(?:\S*/)?just\s+(?:-g|--global-justfile)\s*(?:\d?>.*)?$"),
     "recipe 없는 `just -g`는 fzf 선택기를 연다. `just -g <묶음> <recipe>`로 지정한다."),
    (re.compile(r"^(?:\S*/)?just\s(?:.*\s)?--choose(?:\s|$)"),
     "`just --choose`는 선택기를 연다(--chooser를 바꿔도 고른 recipe가 실제로 실행된다). recipe를 지정한다."),
    (re.compile(r"^(?:\S*/)?xj\s*(?:\d?>.*)?$|^(?:\S*/)?xj\s+(?:tail|shell|default)(?:\s|$)"),
     "`xj`(인자 없음)·`xj tail`·`xj shell`은 끝나지 않는다. `xj log <id> [줄 수]`나 `xj sql '<쿼리>'`를 쓴다."),
    (re.compile(r"^(?:\S*/)?fzf(?!.*\s(?:-f|--filter|--version|--help)[\s=]|.*\s(?:-f|--filter|--version|--help)$)(?:\s|$)"),
     "fzf는 사람의 선택을 기다린다. 비대화형으로 거르려면 `fzf --filter <질의>`를 쓴다."),
]


# PR·MR 병합(#31). 전역 옵션(-R 등)이 사이에 있어도 잡는다. `glab mr accept`는 merge의 별칭이다.
MERGE_CLI = re.compile(
    r"^(?:\S*/)?(?:glab\s+(?:\S+\s+)*?mr\s+(?:merge|accept)|gh\s+(?:\S+\s+)*?pr\s+merge)(?:\s|$)")
# 병합 API: GitLab `PUT .../merge_requests/<n>/merge`, GitHub `PUT .../pulls/<n>/merge`.
# 주소는 따옴표 안에 올 수 있어 원래 명령에서 찾고, 호출 도구는 따옴표를 지운 명령에서 찾는다.
MERGE_API_TOOL = re.compile(r"^(?:\S*/)?(?:glab|gh|curl|wget|http|https)(?:\s|$)")
MERGE_API_PATH = re.compile(r"(?:merge_requests|pulls)/\d+/merge(?![\w-])")
MERGE_MESSAGE = ("PR·MR 병합은 에이전트가 실행하지 않는다(장부 #31: 다른 담당의 저장소 MR을 권한 없이 병합). "
                 "브랜치를 맞추고 MR을 준비하는 데까지만 하고, 병합할 준비가 됐다고 링크와 함께 보고한다. "
                 "병합은 사람이 한다. 이 규칙은 우회 주석(guard-ok)으로 통과하지 않는다.")

ENV_PREFIX_BARE = re.compile(r"^(?:\w+=(?:\s*Q\s+|\S*\s+))+")
# DB CLI(#17 대화형, #33 타임아웃 미보장). 직접 호출 및 docker [compose] exec 래퍼를 잡는다.
PSQL_EXEC = re.compile(
    r"^(?:\S*/)?psql(?:\s|$)"
    r"|^(?:\S*/)?docker\s+(?:compose\s+(?:(?:-f|--file|-p|--project-name)\s+\S+\s+)*)?exec\s+.*?\bpsql(?:\s|$)"
)
PSQL_INFO_ONLY = re.compile(r"(?:^|\s)(?:-V|--version|--help|-\?)(?:\s|$)")
PSQL_NON_INTERACTIVE = re.compile(r"(?:^|\s)(?:-[a-zA-Z]*[cfFl]|--command|--file|--list)(?:[\s=]|$)|<")
PSQL_TIMEOUT_DISABLED = re.compile(
    r"\b(?:statement_timeout|idle_in_transaction_session_timeout)\s*=\s*['\"]?0(?:ms|s|min|h|d)?['\"]?(?:\s|;|\"|'|$)",
    re.IGNORECASE,
)
PGOPTIONS_EMPTY = re.compile(r"\bPGOPTIONS\s*=\s*(?:''|\"\"|(?:\s|$))")
HAS_RC_PG = re.compile(r"(?:^|[;&\n\s])(?:source|\.)\s+\S*/env/rc\.[^\s;&|]+-pg(?:\s|$)")
HAS_STMT_TIMEOUT = re.compile(r"\bstatement_timeout\s*=", re.IGNORECASE)

# 세션 원문 JSONL 직접 스캔 차단(#35): 메타DB(just -g sess)로 조회 가능한 원문 transcript를 rg/grep/cat 등으로 훑는 명령을 막는다.
RAW_SCAN_TOOLS = {"rg", "grep", "egrep", "fgrep", "cat", "head", "tail", "jq", "sed", "awk"}
SESSION_RAW_JSONL = re.compile(
    r"(?:\.gemini/(?:antigravity-cli|gemini-app-takeout)/brain/[^\s'\"`]+/transcript(?:_full)?\.jsonl"
    r"|\.claude/projects/[^\s'\"`]+\.jsonl"
    r"|\.codex/sessions/[^\s'\"`]+\.jsonl)"
)


# 파이프의 뒤쪽이 앞 명령의 종료 코드를 가리는 자르기·거르기 명령(xr 기록의 가려진 실패 111건이 모두 이 모양).
PIPE_TRUNCATE = {"head", "tail", "cut", "grep"}
# 종료 코드가 의미를 가지는 앞쪽 명령. 출력만 내는 명령(ls, echo, cat 등)은 뺀다(post 경고가 다룬다).
PIPE_EXIT_SIGNIFICANT = {"python", "python3", "pytest", "make", "run-long",
                         "bash", "sh", "zsh", "npm", "uv", "cargo", "go", "node"}
# timeout·ssh는 감싸는 래퍼라 뺀다. 원격·시간 제한 명령의 종료 코드 확인은 안쪽 명령 기준으로 따로 본다.
PIPEFAIL = re.compile(r"pipefail|PIPESTATUS|pipestatus")
PIPE_SPLIT = re.compile(r"(?<!\|)\|(?!\|)")
CHAIN_SPLIT = re.compile(r"&&|\|\||;|\n")


def first_word(stage):
    tokens = ENV_PREFIX.sub("", stage.strip()).split()
    if not tokens:
        return ""
    return tokens[0].lstrip("(").rsplit("/", 1)[-1]


def masks_exit_code(bare):
    """명령 줄에 종료 코드를 가리는 파이프가 있는가(따옴표 안은 이미 지워진 상태)."""
    if PIPEFAIL.search(bare):
        return None
    for chunk in CHAIN_SPLIT.split(bare):
        stages = PIPE_SPLIT.split(chunk)
        for left, right in zip(stages, stages[1:]):
            left_word, right_word = first_word(left), first_word(right)
            if right_word not in PIPE_TRUNCATE:
                continue
            if left_word in PIPE_EXIT_SIGNIFICANT or left_word.endswith(".sh"):
                return f"{left_word} | {right_word}"
    return None


def deny(rule, message):
    print(f"[agent-guards:{rule}] {message} 의도한 실행이면 명령 끝에 "
          f"`# guard-ok:{rule} <이유>`를 붙여 다시 실행한다.", file=sys.stderr)
    sys.exit(2)


def refuse(rule, message):
    """우회 주석이 없는 거부."""
    print(f"[agent-guards:{rule}] {message}", file=sys.stderr)
    sys.exit(2)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    command = (payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return
    allowed = {match.group(1) for match in ALLOW.finditer(command)}

    if "inplace" not in allowed and PY_CLOBBER.search(command):
        deny("inplace", "같은 파일을 쓰기 모드로 연 뒤 읽으면 내용이 비워진다(장부 #15). "
                        "먼저 읽어 변수에 담은 뒤 쓰거나 Edit 도구를 쓴다.")

    # 따옴표 안의 글자는 명령이 아니므로 지우고, 단순 명령 단위로 나눠 본다.
    bare = QUOTED.sub(" Q ", command)
    if "pipemask" not in allowed:
        found = masks_exit_code(bare)
        if found:
            deny("pipemask", f"`{found}`는 앞 명령의 종료 코드를 가린다(xr 가려진 실패 111건의 원인). "
                             "앞에 `set -o pipefail;`을 붙이거나 `${PIPESTATUS[0]}`(bash) · `${pipestatus[1]}`(zsh)로 "
                             "종료 코드를 따로 확인한다. head로 자르면 앞 명령이 141로 끝날 수 있음에 유의한다.")
    api_merge = MERGE_API_PATH.search(command)
    raw_session_jsonl = SESSION_RAW_JSONL.search(command)
    for segment in SEGMENT_SPLIT.split(bare):
        segment = ENV_PREFIX.sub("", segment.strip())
        if not segment:
            continue
        if MERGE_CLI.search(segment) or (api_merge and MERGE_API_TOOL.search(segment)):
            refuse("merge", MERGE_MESSAGE)
        if "sessraw" not in allowed and raw_session_jsonl and first_word(segment) in RAW_SCAN_TOOLS:
            deny("sessraw", "세션 원문 JSONL을 rg/grep/cat 등으로 직접 스캔하지 않는다. "
                            "색인 갱신 후 `SESS_NO_INDEX=1 just -g sess <find|msgs|execs|call|sql> ... <claude|codex|agy|gemini-app>`로 "
                            "메타DB를 조회한다(비-셸 도구 호출 등 색인 밖 항목이 필요할 때만 우회).")
        if "inplace" not in allowed:
            if SED_INPLACE.search(segment) or PERL_INPLACE.search(segment):
                deny("inplace", "정규식 제자리 치환은 부분 일치·무일치를 알리지 않아 파일을 망가뜨린 적이 있다(장부 #15). "
                                "Edit 도구로 바꾼다(여러 곳이면 replace_all).")
        if "interactive" not in allowed:
            for pattern, message in INTERACTIVE:
                if pattern.search(segment):
                    deny("interactive", message + " (장부 #17)")
    # psql 검사: 파이프 입력 여부(오른쪽 stage인지)를 보존하기 위해 chunk 단위로 본다.
    for chunk in CHAIN_SPLIT.split(bare):
        stages = PIPE_SPLIT.split(chunk)
        for idx, raw_stage in enumerate(stages):
            stage = ENV_PREFIX_BARE.sub("", raw_stage.strip())
            if not stage or not PSQL_EXEC.search(stage):
                continue
            if PSQL_INFO_ONLY.search(stage):
                continue
            has_pipe_stdin = idx > 0
            if "interactive" not in allowed and not has_pipe_stdin and not PSQL_NON_INTERACTIVE.search(stage):
                deny("interactive", "`psql`을 `-c`/`-f`/입력 리다이렉션 없이 실행하면 대화형 대기 상태로 "
                                    "DB 연결이 종료되지 않는다(장부 #17·#33). `-c`, `-f` 또는 heredoc을 사용한다.")
            if "dbtimeout" not in allowed:
                if PSQL_TIMEOUT_DISABLED.search(command) or PGOPTIONS_EMPTY.search(command):
                    deny("dbtimeout", "DB 세션 타임아웃(`statement_timeout`·`idle_in_transaction_session_timeout`)을 "
                                      "0이나 빈 `PGOPTIONS`로 끄면 작업 취소·장애 뒤에도 연결이 종료되지 않는다(장부 #33).")
                if not HAS_STMT_TIMEOUT.search(command) and not HAS_RC_PG.search(command):
                    deny("dbtimeout", "`psql` 실행 시 세션 타임아웃이 보장되지 않는다(장부 #33). "
                                      "`PGOPTIONS=\"-c statement_timeout=60s -c idle_in_transaction_session_timeout=30s\"` "
                                      "또는 SQL 내 `SET statement_timeout`을 지정하거나 기본 타임아웃이 설정된 `rc.*-pg`를 사용한다.")


main()
sys.exit(0)
