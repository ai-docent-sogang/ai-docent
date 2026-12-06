# AI 도슨트 (AIVY)

외국인 관람객이 국립중앙박물관 조선 회화 앞에서 폰 카메라로 그림을 비추고 물으면, 도슨트가 작품을 알아보고 관람객이 아는 외국 그림과 비교해 답하는 폰 웹앱입니다. 최종 시연 영상 대본은 [시연 시나리오](docs/시연_시나리오.md)에 있습니다. 멘토 전달본은 `deliverables/`에 날짜별로 만듭니다(git 제외).

계획 전체는 [개발계획서](docs/개발계획서.md), 팀원별 할 일은 [역할 가이드](docs/역할_가이드.md), 지금 어디까지 했는지는 [진행 상황](docs/진행상황.md), 서버와 앱이 주고받는 형식은 [API 약속](docs/api.md)에 있습니다.

[Windows 실행 방법 (PowerShell)](#windows에서-실행-powershell)

## 지금 상태 (2026-12-03 기준)

- **화면**: AIVY(FE2). 관람 시작 → 카메라로 그림 비추기 → 마이크를 켜고 말하거나 글로 질문 → 인식된 작품 상세 → My visit 요약 → 관람 종료.
- **대화 방식**: Live 실시간 음성(`WS /ws/live`)이 본선입니다. 폰이 마이크 소리와 3초마다 사진을 보내고, 서버가 Gemini Live로 중계해 음성 답을 돌려줍니다. 답은 질문 언어와 상관없이 한국어로 합니다(12/2 결정). 해설 중에 ■ Stop narration 버튼을 누르면 남은 음성을 버리고 바로 멈춥니다. 연결이 실패하면 화면이 마이크 탭 녹음(한 번 눌러 말하고 다시 눌러 보내기)으로 돌아가 요청·응답 방식(`POST /api/turn`)을 씁니다. 주고받는 형식은 [API 약속](docs/api.md)에 있습니다.
- **작품 인식**: Live 모델이 사진을 보고 작품을 고릅니다(`report_current_artwork`). 모르면 `unknown`입니다. 작품을 알아보면 콘텐츠 DB의 첫 설명(`initial_description`)을 바로 들려줍니다(`LIVE_INTRO`, 기본 `as_written`). 손가락으로 그림을 가리키면 화면이 손 인식(MediaPipe, `static/pointing/`)으로 그 프레임과 좌표를 먼저 보내고, 서버가 기준 이미지 검색(DINOv2, `server/live/pointing.py`)으로 고른 작품을 Live에 알려 줍니다. 가리키기 인식에도 `uv sync --extra recognition`이 필요합니다. `LIVE_RECOGNIZER_FALLBACK=on`이면 `unknown`일 때 기준 이미지 검색(`server/artwork_recognizer.py`, BE2)이 한 번 더 판단합니다(기본 off, `uv sync --extra recognition` 필요).
- **개인화**: 첫 인사에서 출신 국가와 익숙한 미술을 묻고, 화면에서 고른 지역·연령은 Live 첫 메시지의 `profile`로 서버에 갑니다. 비교 작품 순서가 이 프로필로 정해집니다. `/api/turn` 안전망 경로는 화면 선택값을 보내지 않습니다.
- **저장하지 않는 것**: 녹음, 카메라 사진, 세션. 세션은 서버 메모리에만 있다가 서버를 끄면 사라집니다.

## 폴더 구조와 담당

대화 방식이 둘이라 코드를 방식별로 나눠 두었습니다.

- **`live/`**: Live 실시간 음성(WebSocket `/ws/live`). 본선입니다.
- **`pre_live/`**: Live 이전의 요청·응답 방식(`POST /api/turn`, 브라우저 TTS). Live가 끊길 때의 대체 경로이기도 합니다.
- **`archive/`**: 끝난 실험(음성·방식 비교)과 날짜가 지난 문서입니다. 지금 운영·분석에는 쓰지 않으므로 평소에는 열지 않아도 됩니다. 무엇을 왜 옮겼는지는 [`archive/README.md`](archive/README.md)에 있습니다.
- 두 폴더 밖에 있는 파일은 두 방식이 함께 쓰거나(`content.py`, `session.py`, `gemini_client.py`의 `make_client`), 대화 방식과 상관없는 것(인식, 관람 기록, 운영 화면)입니다.

`server/`와 `static/`는 `live/`·`pre_live/`를 모두 가지고, `tests/`는 둘 다, `tools/`는 `live/`만 가집니다(Live 이전 방식에는 따로 둔 도구가 없습니다). 방식 하나만 보려면 그 폴더들만 열면 됩니다.

```text
ai-docent-team/  (저장소 최상위)
├── AGENTS.md, CLAUDE.md   팀 공통 작업 지침, AI 코딩 도구용 안내
├── .env.example           .env 견본 (실제 .env는 git 제외). 관람 기록은 기본 꺼짐
├── docs/
│   ├── 개발계획서.md, 역할_가이드.md, 진행상황.md, 시연_체크리스트.md
│   ├── api.md             서버와 앱이 주고받는 형식 (BE1·FE1)
│   ├── 11-18_통합_인터페이스.md   11/18 전달본에서 각자 내보내는 형식
│   ├── meeting/           지금 유효한 작업 안내(11/19). 지난 회의록·안내·요청은 archive/docs/meeting/
│   └── FE1/               FE1 측정·검토 기록 (음성, 응답 시간, Live, 아이폰·안드로이드 시험, 관람 분석과 모의 데이터)
├── server/      Python 서버
│   ├── app.py            라우터 연결, 세션 시작·끝(/api/session), 첫 화면 (BE1)
│   ├── live/             [Live] 중계와 지시문
│   │   ├── live.py            WebSocket 중계 /ws/live, /live 시험 페이지 (FE1)
│   │   ├── live_config.py     Live 설정, 함수 선언, 지시문 조립 (FE1)
│   │   ├── live_context.py    작품·비교 후보를 지시문에 넣는 글 (BE1)
│   │   ├── live_recognizer_fallback.py  Live가 unknown일 때 기준 이미지 검색으로 한 번 더 판단(기본 off) (FE1)
│   │   ├── live_conversation.py  한 관람의 대화 상태, 함수 호출 응답 (FE1)
│   │   └── live_transcript.py    받아쓰기 정리, 답 속 비교작 찾기 (FE1)
│   ├── pre_live/         [Live 이전] 요청·응답 방식
│   │   ├── turn.py            한 턴 대화 /api/turn (BE1)
│   │   └── docent_reply.py    /api/turn의 Gemini 호출과 답의 모양 (BE1)
│   ├── prompts.py        도슨트 지시문과 첫 인사. 방식별 지시문이 한 파일에 구역으로 나뉨 (BE1, 말투는 FE3 제안)
│   ├── gemini_client.py  Gemini 클라이언트 만들기. 두 방식이 함께 씀 (BE1)
│   ├── session.py        관람 세션 기억 (BE1)
│   ├── content.py        콘텐츠 CSV 읽기, 비교 순서, 작품 근거 글 (BE2)
│   ├── visit_log.py, visit_stats.py, question_labels.py, on_view.py, admin.py
│   │                     관람 기록·집계·운영 화면. 대화 방식과 무관 (FE1)
│   ├── recognition.py, artwork_crop.py, artwork_recognizer.py, catalog.py
│   │                     사진으로 작품 후보 찾기 (BE2. `LIVE_RECOGNIZER_FALLBACK=on`일 때만 Live가 부름)
│   └── logs.py           `/api/turn` 응답 시간 기록 (BE2, 구현돼 있으나 아직 서버가 부르지 않음)
├── static/      폰 웹앱
│   ├── index.html, style.css, app.js
│   │                     AIVY 화면과 흐름. 두 방식의 흐름이 app.js 한 파일에 같이 있음 (FE2. FE1의 세션·카메라·녹음 흐름을 그대로 씀)
│   ├── api.js            서버 요청 (FE1, 글라스 앱이 따를 형식)
│   ├── config.js         서버 주소와 시험용 작품 목록 (FE1)
│   ├── admin.html, admin.js  운영 화면 (FE1)
│   ├── live/             [Live] live_conversation.js, live_mic_worklet.js, live_player.js, live_test.html, live_test.js
│   └── pre_live/         [Live 이전] audio.js(녹음 WAV 변환·음성 출력). 받아쓰기는 Gemini가 하므로 브라우저 STT는 쓰지 않는다
├── glasses/     글라스 앱과 조사 기록 (FE2)
├── data/        콘텐츠 (FE3)
│   ├── artworks.csv, comparisons.csv, comparison_extended.csv
│   ├── scenarios/        대화 시나리오
│   ├── eval/             평가 질문 세트와 측정 결과 (data/eval/README.md)
│   ├── reference/        기준 이미지 목록표와 벡터 (BE2, data/reference/README.md)
│   ├── kb/               e뮤지엄 해설 DB
│   └── incoming/         Drive에서 받은 원본 이미지·해설 (git 제외)
├── tools/       검사·측정·DB 만들기 도구 (담당은 파일마다 다름)
│   ├── live/             [Live] live_relay_spike.py(중계 시험대, 포트 8013), fake_browser_live.py, live_frame_recognition.py (FE1)
│   ├── build_manifest.py, build_index.py, emuseum_page.py, make_answer_sheet.py
│   │                     이미지 목록표·벡터·인식 정답표 (BE2)
│   ├── check_content.py   콘텐츠 CSV 검사 (BE2, 구현됨. errors가 0이 아니면 서버를 켜지 않는다)
│   ├── eval_recognition.py  인식 정답률 도구 자리 (BE2, 아직 구현 안 됨)
│   └── classify_questions.py, make_visit_analytics_mock_report.py, make_mock_visits.py
│                         관람 분석 측정과 운영 화면용 가짜 기록 (FE1, make_mock_visits 사용법은 파일 머리 주석)
├── tests/       시험 (FE1). 실행 방법은 각 파일 맨 위 주석
│   ├── live/             [Live] 세션 수명, 질문 턴, 관람 식별, 화면 대화·마이크·재생
│   ├── pre_live/         [Live 이전] /api/turn의 비교쌍 필터
│   └── sandbox.py, test_admin_*, test_on_view.py, test_visit_log.py, test_visit_stats.py
│                         공통·운영·기록 시험
├── archive/     끝난 실험과 지난 문서. 지금 운영·분석에는 쓰지 않는다. 원래 경로를 그대로 따라 둠 (archive/README.md)
└── .github/rulesets/     main 브랜치 보호 규칙
```

**옛 경로를 찾는다면.** 2026-11-23에 파일을 옮겼습니다. 11/23 이전에 쓴 문서(진행상황, 회의록, 측정 기록)에 적힌 경로는 그대로 두었습니다. 아래로 바꿔 읽으면 됩니다.

| 옛 경로 | 새 경로 |
| --- | --- |
| `server/live*.py` | `server/live/live*.py` |
| `server/ask.py` (`POST /api/ask`, 11/23 폐기) | `archive/server/pre_live/ask.py` |
| `server/app.py`의 `/api/turn` | `server/pre_live/turn.py` |
| `server/gemini_client.py`의 `DocentReply`, `ask_docent` | `server/pre_live/docent_reply.py` |
| `server/ask.py`의 `build_artwork_context` | `server/content.py` |
| `static/live_*` | `static/live/live_*` |
| `static/audio.js` | `static/pre_live/` |
| `static/stt.js` (브라우저 STT, 11/23 사용 안 함) | `archive/static/pre_live/stt.js` |
| `tools/live_relay_spike.py` 등 Live 도구 4개 | `tools/live/` |
| `tests/test_live_*`, `test_question_turn`, `test_visit_identity` | `tests/live/` |
| `tests/test_ask.mjs` | `archive/tests/pre_live/test_ask.mjs` (`/api/ask` 폐기) |
| `tests/test_stt.mjs` | `archive/tests/pre_live/test_stt.mjs` |
| `experiments/voice/`, `tools/compare_modes.py`, `tools/live/probe_live_audio.py` | `archive/` 아래 같은 경로 (11/23 두 번째 정리) |
| `data/eval/mode_comparison*.csv`, `data/eval/voice_*.json` | `archive/data/eval/` |
| `docs/meeting/`의 11/11 회의록·11/12 안내·11/16 요청, `docs/FE1/FE1_음성_실험_2026-11-11.md` | `archive/docs/` 아래 같은 경로 |

각 파일 맨 위 주석에 담당, 하는 일, 같이 보는 파일이 적혀 있습니다.

## 준비

저장소 최상위 폴더에서 실행합니다.

```bash
uv sync
```

```bash
cp .env.example .env
```

`.env`에 `GEMINI_API_KEY`를 넣은 뒤(서버가 이 폴더의 `.env`를 자동으로 읽습니다), 계정에서 쓸 수 있는 모델 ID를 확인해 `GEMINI_MODEL`에 적습니다. 오디오·이미지 입력을 지원하는 Flash 계열을 권장합니다.

```bash
uv run python -m server.gemini_client --list-models
```

Live에 필요한 WebSocket 패키지는 `uv sync`로 함께 설치됩니다.

## Windows에서 실행 (PowerShell)

1. Git과 uv가 없다면 PowerShell에서 설치합니다. 설치 후 PowerShell을 다시 엽니다. [uv 설치 문서](https://docs.astral.sh/uv/getting-started/installation/#winget)

   ```powershell
   winget install --id Git.Git -e
   winget install --id astral-sh.uv -e
   ```

2. 저장소를 받고 의존성을 설치합니다. 이미 받은 경우 `README.md`와 `pyproject.toml`이 있는 폴더에서 `uv sync`부터 실행합니다.

   ```powershell
   git clone https://github.com/ai-docent-sogang/ai-docent.git
   Set-Location ai-docent
   uv sync
   ```

3. `.env`를 열어 `GEMINI_API_KEY`를 입력하고 저장합니다. 키는 Google AI Studio에서 발급받으며 `.env`는 커밋하지 않습니다.

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   notepad .env
   ```

   아래 명령으로 계정에서 쓸 수 있는 모델을 확인하고, 오디오·이미지 입력을 지원하는 모델 ID를 `.env`의 `GEMINI_MODEL`에 적습니다. `LIVE_MODEL`은 팀에서 사용 중인 Live 음성 모델 ID로 설정합니다.

   ```powershell
   uv run python -m server.gemini_client --list-models
   ```

4. 서버를 시작합니다.

   ```powershell
   uv run --extra recognition uvicorn server.app:app --host 127.0.0.1 --port 8000
   ```

   같은 PC의 Edge나 Chrome에서 `http://localhost:8000`을 엽니다. 이 명령은 같은 PC에서만 접속됩니다. 폰으로 시험하려면 HTTPS 주소가 필요하므로 아래 [실행](#실행)의 Cloudflare 터널을 씁니다(Windows 설치: `winget install --id Cloudflare.cloudflared -e`). 관람을 시작하고 카메라·마이크 권한을 허용합니다. 운영 화면은 `http://localhost:8000/admin`에서 확인할 수 있습니다. 서버를 종료하려면 PowerShell에서 `Ctrl+C`를 누릅니다.

Windows에서 콘텐츠 CSV를 검사할 때도 저장소 최상위 폴더에서 실행합니다.

```powershell
uv run python -m tools.check_content
```

## 실행

```bash
uv run --extra recognition uvicorn server.app:app --host 0.0.0.0 --port 8000
```

`--extra recognition`을 빼면 `uv run`이 실행 전에 가리키기 인식 패키지(pillow·torch 등)를 지웁니다. 그러면 가리키기가 동작하지 않고, 서버를 켤 때 `[live] 경고` 줄이 나옵니다.

아이폰 Safari는 HTTPS 주소에서만 카메라와 마이크를 허용합니다. 다음 두 방법 중 하나를 사용합니다.

**A. Cloudflare 임시 터널 (권장)**: 인증서 설정이 필요 없고 LTE에서도 접속됩니다. 다른 터미널에서 실행한 뒤 출력된 `https://….trycloudflare.com` 주소를 아이폰에서 엽니다.

```bash
cloudflared tunnel --url http://localhost:8000
```

**B. 같은 Wi-Fi + 자체 서명 인증서**: `<노트북 IP>`를 실제 주소로 바꿔 인증서를 만들고 HTTPS로 실행합니다. 아이폰에서 `https://<노트북 IP>:8443`를 열고 경고 화면에서 "웹 사이트 방문"을 누릅니다.

```bash
mkdir -p certs && openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout certs/key.pem -out certs/cert.pem -subj "/CN=docent" -addext "subjectAltName=IP:<노트북 IP>"
```

```bash
uv run --extra recognition uvicorn server.app:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/key.pem --ssl-certfile certs/cert.pem
```

**운영 화면(/admin) 확인**: 서버를 켠 노트북에서 `http://localhost:8000/admin`을 엽니다. 인증이 없으므로 터널 주소로 열지 않고 로컬에서만 씁니다([시연 체크리스트](docs/시연_체크리스트.md)).

- 탭 세 개: 대시보드, 질문 라벨, 작품 켜기/끄기.
- 숫자는 `logs/`의 관람 기록에서 계산합니다. 기록은 기본이 꺼져 있으므로 `.env`에 `LIVE_VISIT_LOG=team`을 켜고 서버를 다시 켠 뒤 폰으로 관람해야 쌓입니다. 기록이 없으면 화면이 비어 있습니다.
- 작품 켜기/끄기는 메모리에만 남아 서버를 다시 켜면 처음 상태로 돌아옵니다. 항상 끌 작품은 `.env`의 `LIVE_OFF_ARTWORKS`에 씁니다.
- 운영 화면을 채워 보는 가짜 기록 생성기는 `tools/make_mock_visits.py`(사용법은 파일 머리 주석)입니다. 화면에 "가짜 자료"가 표시됩니다.
- 집계 방법과 API 형식은 [API 약속](docs/api.md)의 운영 절에 있습니다.

**Live 시험대**: 운영 서버와 별개로 포트 8013에 띄웁니다. 터널도 8013으로 걸고 아이폰에서 `/live`를 엽니다. 시험 절차는 [아이폰 시험](docs/FE1/FE1_아이폰_시험.md)에 있습니다. 안드로이드 Chrome에서 운영 화면(`/`)을 시험할 때는 [안드로이드 시험](docs/FE1/FE1_안드로이드_시험.md) 표를 채웁니다.

```bash
PYTHONPATH=. uv run uvicorn --app-dir tools/live live_relay_spike:app --port 8013
```

## 시험

시험은 pytest가 아니라 파일을 하나씩 스크립트로 실행합니다(pytest로는 수집되지 않습니다).

```bash
PYTHONPATH=. uv run python tests/live/test_live_session_lifetime.py
PYTHONPATH=. uv run python tests/live/test_question_turn.py
PYTHONPATH=. uv run python tests/live/test_visit_identity.py
PYTHONPATH=. uv run python tests/pre_live/test_comparison_filter.py
PYTHONPATH=. uv run python tests/test_admin_api.py
PYTHONPATH=. uv run python tests/test_on_view.py
PYTHONPATH=. uv run python tests/test_visit_log.py
PYTHONPATH=. uv run python tests/test_visit_stats.py
node tests/live/test_live_conversation.mjs
node tests/live/test_live_mic.mjs
node tests/live/test_live_player.mjs
node tests/test_admin_view.mjs
```

서버나 Gemini 없이 돌아갑니다. 콘텐츠 CSV를 고친 뒤에는 검사 도구도 돌립니다.

```bash
PYTHONPATH=. uv run python -m tools.check_content
```

## 시연 순서

1. 아이폰에 이어폰을 연결하고 무음 모드를 끕니다. 무음 모드에서는 음성이 나오지 않을 수 있습니다.
2. 첫 화면에서 지역과 연령대를 고르고 **START EXPLORING**을 누른 뒤 카메라·마이크 접근을 허용합니다. 도슨트가 인사하며 어디서 왔는지, 어떤 미술을 좋아하는지 묻습니다.
3. Live가 연결되면 버튼 없이 그냥 말합니다. 예: "I'm from France and I love Impressionism." Live 연결이 실패하면 마이크 버튼이 탭 녹음으로 바뀌고 `/api/turn`으로 돌아갑니다. 마이크 버튼은 한 번 누르면 음소거, 다시 누르면 입력 재개입니다.
4. 모니터나 인쇄물의 작품을 비추고 질문합니다. 예: "What am I looking at?", "Can you compare it with something I know?"
5. 작품을 알아보면 카메라 위에 **ARTWORK RECOGNIZED** 칩이 뜹니다. 누르면 작품 상세와 쓰인 비교 작품이 나옵니다.
6. 오른쪽 위 **My visit**에서 이번 관람에서 본 작품과 비교 수를 보고, **END VISIT**으로 관람을 끝냅니다. 서버의 세션도 함께 지워집니다.

말하기가 어려운 환경에서는 입력창에 질문을 입력해도 됩니다. 카메라가 작품이 아닌 곳을 비추고 있으면 작품 이름을 말해도 `unknown`이 나올 수 있으니, 질문할 때는 그림을 비춥니다.

## 콘텐츠

시연 작품은 `data/artworks.csv`, 비교 작품은 `data/comparisons.csv`에 있습니다.

| ID | 작품 (국립중앙박물관 소장품번호) | 비교 작품 |
| --- | --- | --- |
| `JS_INWANG` | 정선, 인왕제색도 (건희 1) | Paul Cézanne 「Mont Sainte-Victoire」 / Katsushika Hokusai 「South Wind, Clear Sky (Gaifū kaisei), also known a…」 / Sesson Shūkei 「Landscape with Rocky Precipice」 |
| `KHD_SSIREUM` | 김홍도, 씨름 《단원 풍속도첩》 (본관 6504-22) | Pieter Bruegel the Elder 「Peasant Wedding」 / Katsushika Hokusai 「The Sumo Wrestlers Wadagahara Jinshirō and Kachōza…」 |
| `KHD_SEODANG` | 김홍도, 서당 《단원 풍속도첩》 (본관 6504-23) | Pieter Bruegel the Elder 「Children's Games」 |
| `KSH_SELF` | 강세황 초상 자필본 (구 10562) | Albrecht Dürer 「Self-Portrait with Fur-Trimmed Robe」 / Rembrandt 「Self Portrait at the Age of 63」 |
| `KJH_SEHAN` | 김정희, 세한도 (증 10000) | Kano Sansetsu 「Wang Ziyou Visiting Dai Andao on a Snowy Evening」 |
| `LIM_GANGSAN` | 이인문, 강산무진도 (덕수 927) | Wang Yuanqi 「Streams and Mountains without End」 / Wang Hui and assistants 「The Kangxi Emperor’s Southern Inspection Tour, Scr…」 / Sakai Ōho 「Six Jewel Rivers」 / Unkoku Tōgan 「Landscape of the Four Seasons」 |
| `KHD_CHUSEONG` | 김홍도, 추성부도 (건희 16) | Painting by Ike no Taiga 「Autumn Landscape」 |
| `SYB_BABY` | 신윤복, 아기 업은 여인 (덕수 2291-13) | Kitagawa Utamaro 「Mother and Child」 / Mary Cassatt 「Mother and Child (Baby Getting Up from His Nap)」 |
| `CHAEKGADO_6` | 책가도 6곡병 (건희 4123) | Frederic Thomas Somerby 「Trompe l'oeil Painting」 |
| `LA_DOGS` | 이암, 어미개와 강아지 (본관 255) | Nagasawa Rosetsu 「Puppies in the Snow」 |
| `SSD_CHOCHUNG` | 전 신사임당, 초충도 (신수 3550) | Qi Baishi 「Insects and Plants」 / Maria Sibylla Merian 「Study of Capers, Gorse, and a Beetle」 |

작품 11점과 비교쌍 20건은 모두 FE3 검토를 거쳐 `verification_status=verified`입니다(`checked_at` 2026-11-18). 작품 사실(`key_facts`)은 e뮤지엄 작품 페이지(`official_url`)에서, 비교쌍의 유사점·차이점은 양쪽 작품의 공식 소장품 기록에서 옮겼습니다. 페이지로 확인하지 못한 문장은 `unverified_facts`에 남겼고 서버는 이 열을 읽지 않습니다.

- **서화실 실제 전시 여부(`on_view_status`)는 11점 모두 아직 "확인 필요"입니다.** 시연 전에 현장과 박물관 공식 사이트에서 확인하고, 전시되지 않은 작품은 뺍니다.
- 서버는 아직 `verification_status`로 거르지 않습니다(`server/content.py`). 지금은 모두 verified지만, 검증 안 된 행이 생기면 시연 전에 빼야 합니다.
- 도슨트는 CSV에 있는 내용만 말하도록 지시되어 있으므로, CSV의 오류는 그대로 음성으로 전달됩니다.

`key_facts`, `similarities`, `differences`는 `|`로, `profile_tags`는 `;`로 구분합니다. 작품을 추가하면 서버를 다시 시작합니다.
