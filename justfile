set shell := ["bash", "-euo", "pipefail", "-c"]

hook_src := justfile_directory() / "hooks/deny-bash.py"
hook_dst := env("GUARD_HOOK_DST", home_directory() / ".claude/hooks/deny-bash.py")
settings := env("GUARD_SETTINGS", home_directory() / ".claude/settings.json")
feedback := home_directory() / "session-tools/record-feedback"

# recipe 목록
default:
    @just --list

# 이 작업이 끝났는가: 소스 시험, 설치본이 소스와 같은지, 설치본 시험, settings.json 등록. 종료 코드 0 = 완료
check:
    #!/usr/bin/env bash
    set -uo pipefail
    fail=0
    step() { local name="$1"; shift; if out="$("$@" 2>&1)"; then echo "PASS  $name"; else echo "FAIL  $name"; echo "$out" | tail -15 | sed 's/^/      /'; fail=1; fi; }
    step "소스 hook 시험"            /usr/bin/python3 -I tests/test_deny_bash.py
    step "설치본이 소스와 같다"      cmp '{{hook_src}}' '{{hook_dst}}'
    step "설치본 실행 권한"          test -x '{{hook_dst}}'
    step "설치본 hook 시험"          env GUARD_HOOK='{{hook_dst}}' /usr/bin/python3 -I tests/test_deny_bash.py
    step "settings.json 등록(Bash)" /usr/bin/python3 -I tests/registered.py '{{settings}}' '{{hook_dst}}'
    if [ "$fail" -eq 0 ]; then echo "CHECK PASS"; else echo "CHECK FAIL"; fi
    exit "$fail"

# 지금 상태가 무엇인가: 값마다 이름표를 붙여 출력한다(판정은 check가 한다)
status:
    #!/usr/bin/env bash
    set -uo pipefail
    sum() { if [ -f "$1" ]; then shasum -a 256 "$1" | cut -c1-12; else echo "없음"; fi; }
    echo "소스 hook 지문:      $(sum '{{hook_src}}')"
    echo "설치본 hook 지문:    $(sum '{{hook_dst}}')  ({{hook_dst}})"
    if /usr/bin/python3 -I tests/registered.py '{{settings}}' '{{hook_dst}}' >/dev/null 2>&1; then echo "settings.json 등록:  됨"; else echo "settings.json 등록:  안 됨"; fi
    echo "git 미커밋 변경:     $(git status --porcelain | wc -l | tr -d ' ')개 파일"
    echo "장부 패턴 상태:"
    for id in 15 17 31 33 35; do '{{feedback}}' show "$id" 2>/dev/null | head -1 | sed 's/^/  /' || echo "  #$id 조회 실패"; done

# 시험할 환경이 준비됐는가: 빠진 준비물을 나열한다. 종료 코드 1 = 준비 안 됨
doctor:
    #!/usr/bin/env bash
    set -uo pipefail
    missing=0
    need() { if "${@:2}" >/dev/null 2>&1; then echo "있음  $1"; else echo "없음  $1"; missing=1; fi; }
    need "/usr/bin/python3 (hook의 shebang)"  test -x /usr/bin/python3
    need "hook 소스 실행 권한"                 test -x '{{hook_src}}'
    need "설치 폴더 $(dirname '{{hook_dst}}')" test -d "$(dirname '{{hook_dst}}')"
    need "settings.json이 JSON으로 읽힌다"     /usr/bin/python3 -I -c 'import json,sys; json.load(open(sys.argv[1]))' '{{settings}}'
    need "record-feedback"                     test -x '{{feedback}}'
    exit "$missing"

# 소스 시험을 통과하면 hook을 설치 위치에 복사한다. settings.json 등록은 하지 않는다(README 참고)
install:
    /usr/bin/python3 -I tests/test_deny_bash.py
    install -m 755 '{{hook_src}}' '{{hook_dst}}'
    @echo "설치: {{hook_dst}}"

# Codex에 독립된 guard를 설치하고 기존 hooks.json에 등록한다.
codex-install:
    /usr/bin/python3 -I tests/test_deny_bash.py
    /usr/bin/python3 -I tests/test_stop_japanese.py
    /usr/bin/python3 -I tests/test_codex_install.py
    /usr/bin/python3 -I scripts/codex_install.py

codex-test:
    /usr/bin/python3 -I tests/test_deny_bash.py
    /usr/bin/python3 -I tests/test_stop_japanese.py
    /usr/bin/python3 -I tests/test_codex_install.py

# 설치본과 등록 상태를 검사한다. 신뢰 승인은 /hooks에서 별도로 확인한다.
codex-check:
    #!/usr/bin/env bash
    set -euo pipefail
    codex_home="${CODEX_HOME:-$HOME/.codex}"
    dst="${GUARD_HOOK_DST:-$codex_home/hooks/deny-bash.py}"
    cmp '{{hook_src}}' "$dst"
    test -x "$dst"
    GUARD_HOOK="$dst" /usr/bin/python3 -I tests/test_deny_bash.py
    /usr/bin/python3 -I scripts/codex_check.py "$codex_home/hooks.json" "$dst"
