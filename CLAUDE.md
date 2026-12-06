# CLAUDE.md

Claude Code가 이 저장소에서 작업할 때 읽는 파일이다. 팀 공통 규칙은 AGENTS.md에 있고, 아래 줄이 그 내용을 그대로 불러온다.

@AGENTS.md

## 작업 전에 읽을 문서

- 목표·범위·일정: `docs/개발계획서.md`
- 누가 어떤 파일을 맡는지: `docs/역할_가이드.md` (각 파일 맨 위 주석에도 담당이 적혀 있다)
- 서버와 앱이 주고받는 형식: `docs/api.md`. 이 형식을 바꾸려면 BE1과 FE1이 먼저 합의해야 한다.
- 지금 어디까지 했는지: `docs/진행상황.md`
- 팀이 정한 것: `docs/결정사항.md`. 결정을 새로 내리면 구현 브랜치와 상관없이 그날 이 파일에 한 줄 적는다.

## 실행과 확인

- 설치: `uv sync` (사진 인식까지 쓰려면 `uv sync --extra recognition`)
- 서버: `uv run --extra recognition uvicorn server.app:app --host 0.0.0.0 --port 8000`
  - `--extra recognition`을 빼면 `uv run`이 실행 전에 인식 패키지(pillow·torch)를 지워 가리키기가 동작하지 않는다(12/7 폰 시험). 서버를 켤 때 `[live] 경고` 줄이 없어야 한다.
- 콘텐츠 CSV를 고친 뒤에는 검사 도구를 돌린다: `PYTHONPATH=. uv run python -m tools.check_content`. errors가 0이어야 한다(2026-11-24 기준 0 errors, 18 warnings). 그다음 서버를 다시 켜서 확인한다.
- 프롬프트나 콘텐츠를 바꾼 뒤에는 서버를 다시 켜고, `data/eval/questions.csv`의 같은 질문 세트로 바꾸기 전과 후를 비교한다.

## Claude가 지킬 것

- `main`에 직접 커밋하지 않는다. `이름/작업내용` 브랜치에서 작업하고 PR로 올린다. PR 설명에는 무엇을 바꿨고 어떻게 확인했는지 쓴다.
- 작품 사실은 `data/`의 CSV에 있는 내용만 쓴다. 새 사실을 추가할 때는 출처 URL과 확인일을 함께 적고, 확인하지 못하면 "확인 필요"로 남긴다.
- 작업을 마치면 `docs/진행상황.md`에 한 일과 다음 할 일을 짧게 추가한다.
