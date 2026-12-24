# agent-guards

지적 장부(`~/session-tools/record-feedback`)에서 재발한 에이전트 실수를 글 규칙이 아니라 코드로 막는 가드 모음.
전략과 패턴 분류는 "검증 게이트 도입 전략" 문서에 있다.

## 들어 있는 가드

| 장부 패턴 | 가드 | 위치 |
|---|---|---|
| #15 치환 편집으로 파일 훼손 | `sed -i`·`perl -i`·쓰기 모드로 연 파일을 다시 읽는 python 한 줄을 거부 | `hooks/deny-bash.py` 규칙 `inplace` |
| #17 끝나지 않는 명령 | `select-*-session`(index 없음)·recipe 없는 `just -g`·`just --choose`·`xj tail`·`fzf`·대화형 `psql`을 거부 | `hooks/deny-bash.py` 규칙 `interactive` |
| #33 종료·타임아웃 미보장 DB 연결 | 세션 타임아웃이 보장되지 않거나(`rc.*-pg`·`statement_timeout` 없음) 0으로 끈 `psql` 실행을 거부 | `hooks/deny-bash.py` 규칙 `dbtimeout` |
| #35 세션 원문 JSONL 직접 스캔 | `just -g sess` 대신 세션 원문 JSONL(`transcript.jsonl`, Gemini 앱 Takeout의 `transcript_full.jsonl` 등)을 `rg`·`grep`·`cat`·`jq` 등으로 직접 스캔하는 명령을 거부 | `hooks/deny-bash.py` 규칙 `sessraw` |
| #1 proxy-check, #9 확인 없는 보고 | Stop: 턴에서 확인·반영 주장을 했는데 Bash 호출이 없으면 경고(차단 안 함) | `hooks/stop-verify-claim.py` (경고 전용, 등록은 settings.json Stop) |
| #31 PR·MR 무단 병합 | `glab mr merge`·`glab mr accept`·`gh pr merge`와 병합 API 호출(`.../merge_requests/<n>/merge`, `.../pulls/<n>/merge`)을 거부. 우회 주석이 통하지 않는다 | `hooks/deny-bash.py` 규칙 `merge` |
| #12 일본어 혼입 | Codex Stop: 마지막 응답의 히라가나·가타카나(반각·확장 포함)를 감지하면 재작성을 요청 | `hooks/stop-japanese.py` |
| #27 glob 불일치 | 에이전트 셸에서만 zsh `nomatch` 해제 | `~/.zshenv` (이 저장소 밖) |

hook은 PreToolUse(Bash)에서 명령을 거부만 한다(종료 코드 2, 이유는 stderr). 입력은 바꾸지 않는다.

Codex CLI에는 `just codex-install`로 설치한다. `$CODEX_HOME`(기본 `~/.codex`)의 `hooks/deny-bash.py`에 복사하고 `hooks.json`에 Bash PreToolUse를 추가한다. 기존 hook은 보존하고 설정 변경 전 백업을 남긴다. `just codex-test`는 소스와 격리 설치를, `just codex-check`는 설치본과 등록을 시험한다. 설치 후 Codex의 `/hooks`에서 새 hook을 검토하고 신뢰 승인해야 실행된다. 에이전트 실행 환경에 따라 hook 자체의 파일 접근도 제한될 수 있다.
Stop 가드는 마지막 응답에만 적용되며, 이미 표시된 중간 진행 메시지나 스트리밍 출력을 회수하지 못한다. 한자는 한국어·중국어와 공유하므로 판정하지 않는다. 일본어 인용이나 일본어 작성 요청도 가나가 있으면 차단된다. `last_assistant_message`가 없는 환경에서는 검사할 수 없다.

일본어 Stop 가드는 기본적으로 `~/gitclone/nihongo`와 하위 디렉터리를 제외한다. `JAPANESE_GUARD_EXEMPT_DIRS`에 OS 경로 구분자(`:` 등)로 나눈 절대 경로를 지정하면 기본 목록을 대체하며, 빈 값은 예외를 없앤다. 훅 입력의 `cwd` 기준이며, 심볼릭 링크를 해석해 경로 경계까지 비교한다. `cwd`가 없거나 상대 경로면 예외 없이 검사한다.
의도한 실행이면 명령에 `# guard-ok:<규칙> <이유>` 주석을 붙인다. `merge` 규칙은 예외로, 주석을 붙여도 거부한다(병합은 사람이 한다).

## 작업 방식

완료 여부는 `just check`의 종료 코드로만 판정한다.

| recipe | 답하는 질문 |
|---|---|
| `just check` | 끝났는가: 소스 시험, 설치본이 소스와 같은지, 설치본 시험, `settings.json` 등록 |
| `just status` | 지금 상태가 무엇인가: 소스·설치본 지문, 등록 여부, 장부 패턴 상태 |
| `just doctor` | 시험할 환경이 준비됐는가 |
| `just install` | 소스 시험을 통과하면 hook을 `~/.claude/hooks/`에 복사 |

`settings.json` 등록은 한 번만 손으로 한다. `hooks.PreToolUse`에 다음 묶음을 넣는다.

```json
{ "matcher": "Bash", "hooks": [{ "type": "command", "command": "~/.claude/hooks/deny-bash.py", "timeout": 5 }] }
```

## 규칙을 더할 때

1. 장부의 발생 기록에서 실패한 명령을 `tests/test_deny_bash.py`의 `DENY`에, 평소 쓰는 비슷한 명령을 `ALLOW`에 넣는다.
2. `hooks/deny-bash.py`에 규칙을 넣고 `just install`, `just check`.
3. 대화형 세션에서 막혀야 할 명령을 실제로 한 번 실행해 본다. 헤드리스 시험만으로 닫지 않는다.
4. `record-feedback resolve <패턴> --layer hook --ref <위치>`.
