# AI 도슨트 (AIVY)

AIVY는 국립중앙박물관 조선 회화를 감상하는 외국인 관람객을 위한 모바일 웹앱입니다. 휴대폰 카메라로 작품을 비추거나 손가락으로 가리키면, Gemini Live 도슨트가 작품을 알아보고 한국어로 설명합니다. 익숙한 해외 작품과 비교해 달라고 물을 수 있고, 관람이 끝나면 본 작품과 비교 작품을 확인할 수 있습니다.

[설치와 설정](#설치와-설정) · [휴대폰에서 실행](#실행) · [시연 순서](#시연-순서) · [음성 변경](docs/도슨트_음성_설정.md)

## 설치와 설정

Python 3.10 이상과 [uv](https://docs.astral.sh/uv/getting-started/installation/)가 필요합니다. 저장소가 없다면 `git clone https://github.com/ai-docent-sogang/ai-docent.git`으로 받은 뒤 `ai-docent` 폴더를 엽니다. 아래 명령은 저장소 최상위 폴더에서 실행하세요.

```bash
uv sync --extra recognition
test -f .env || cp .env.example .env
```

### Windows에서 실행 (PowerShell)

Git과 uv가 없으면 `winget install --id Git.Git -e`와 `winget install --id astral-sh.uv -e`로 설치한 뒤 PowerShell을 다시 여세요. 저장소 최상위 폴더에서 아래 명령을 실행합니다. 서버와 터널 실행 명령은 Windows에서도 같습니다.

```powershell
uv sync --extra recognition
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

### .env 설정

| 설정 | 넣을 값 |
| --- | --- |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/)에서 발급한 키 |
| `GEMINI_MODEL` | 가리킨 그림의 영역 찾기와 탭 녹음 답변에 쓰는 일반 Gemini 모델 ID. 이미지와 오디오 입력을 지원하는 모델을 사용합니다. |
| `LIVE_MODEL` | 실시간 음성 대화에 쓰는 Live 모델 ID. 팀 시연 값은 `.env.example`에서 확인합니다. |

계정에서 쓸 수 있는 모델 ID는 `uv run --extra recognition python -m server.gemini_client --list-models`로 조회합니다. API 키는 서버의 `.env`에 두고 커밋하지 않습니다.

가리키기 인식은 `data/incoming/exhibit_11/reference/`의 시연용 기준 파일 `demo_manifest.csv`와 `index_demo.npz`를 사용합니다. 두 파일은 저장소에 포함돼 있습니다. [기준 이미지 데이터 설명](data/reference/README.md)

## 실행

1. 서버를 시작합니다. 설치할 때와 마찬가지로 실행 명령에도 `--extra recognition`을 붙여 가리키기 인식에 필요한 의존성을 유지합니다.

   ```bash
   uv run --extra recognition uvicorn server.app:app --host 127.0.0.1 --port 8000
   ```

2. 같은 컴퓨터에서 확인하려면 브라우저로 `http://127.0.0.1:8000/`을 엽니다. 휴대폰에서는 카메라와 마이크를 쓰려면 HTTPS가 필요합니다. Cloudflare 터널을 쓰려면 [cloudflared](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/)를 설치하고 다른 터미널에서 실행합니다.

   ```bash
   cloudflared tunnel --url http://127.0.0.1:8000
   ```

3. 터널이 출력한 `https://….trycloudflare.com` 주소를 아이폰 Safari나 안드로이드 Chrome에서 열고, 카메라와 마이크 사용을 허용합니다. 서버 포트를 바꿨다면 터널 명령에도 같은 포트를 쓰세요.

서버가 다른 폴더의 환경 파일을 읽어야 하면 실행 명령 끝에 `--env-file "/경로/.env"`를 추가합니다. 시연을 끝낸 뒤 각 터미널에서 `Ctrl+C`로 서버와 터널을 종료할 수 있습니다.

### 같은 Wi-Fi에서 HTTPS로 실행

임시 터널 없이 같은 Wi-Fi에서 실행하려면 맥이나 Linux 서버에서 자체 서명 인증서를 만듭니다. 예시의 IP를 서버 컴퓨터의 실제 IP로 바꾸세요.

```bash
mkdir -p certs
LAN_IP=192.168.1.10
openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -keyout certs/key.pem -out certs/cert.pem \
  -subj "/CN=docent" -addext "subjectAltName=IP:$LAN_IP"
uv run --extra recognition uvicorn server.app:app --host "$LAN_IP" --port 8443 \
  --ssl-keyfile certs/key.pem --ssl-certfile certs/cert.pem
```

휴대폰에서 `https://<서버 IP>:8443`를 열고 브라우저의 인증서 경고에서 접속을 허용합니다.

## 시연 순서

1. 첫 화면에서 지역, 연령대, 관람 유형을 고른 뒤 **START EXPLORING**을 누릅니다. 도슨트가 국립중앙박물관 도슨트로 인사하고 카메라로 그림을 비춰 달라고 안내합니다.
2. 카메라로 그림을 비춥니다. 여러 작품이 한 화면에 있으면 손가락으로 원하는 그림을 가리킵니다. 인식한 작품의 제목을 누르면 상세를 볼 수 있습니다.
3. 한국어로 질문하거나 글로 입력합니다. 예를 들어 씨름을 비추고 “유럽에도 이 그림과 비슷한 작품이 있나요?”라고 물어봅니다. **Stop narration**은 현재 해설을 멈추고, 마이크 버튼은 관람객의 음성 입력을 켜거나 끕니다.
4. **My visit**을 열어 관람 작품과 비교 작품을 확인합니다. 비교 작품의 제목·작가·소장처는 영문 콘텐츠를 우선 사용합니다. **END VISIT**을 누르면 관람이 끝나고 세션 기록이 폐기됩니다.

관람 유형별 기본 음성은 **Facilitator**에 `Sulafat`, **Experience Seeker**에 `Laomedeia`, **Professional/Hobbyist**에 `Charon`입니다. 관람을 시작할 때 고른 음성은 재연결해도 같은 관람에서 유지됩니다. 연령대별 설정과 변경 절차는 [도슨트 음성 설정](docs/도슨트_음성_설정.md)을 참고하세요.

[시연 시나리오](docs/시연_시나리오.md) · [시연 체크리스트](docs/시연_체크리스트.md)

## 연결과 음성 문제 확인

| 증상 | 확인할 것 |
| --- | --- |
| 휴대폰에서 카메라나 마이크가 열리지 않음 | HTTPS 주소인지 확인하고 브라우저에서 카메라·마이크 권한을 허용합니다. |
| 가리켜도 작품을 찾지 못함 | 서버 실행에 `--extra recognition`이 있는지, `GEMINI_MODEL`에 일반 모델을 지정했는지, 시연용 기준 파일 두 개가 있는지 확인합니다. |
| 처음부터 Live에 연결되지 않음 | 앱은 탭 녹음 방식으로 전환합니다. 마이크 버튼을 눌러 말하고 다시 눌러 질문을 보냅니다. 실시간 시연을 하려면 서버의 Live 설정과 연결 오류를 확인하세요. |
| 관람 도중 연결이 끊김 | Live가 재연결되는 동안 글 질문은 입력창에 남습니다. 연결이 돌아오면 다시 보내세요. |
| 들리는 해설과 말풍선이 다름 | 말풍선은 Gemini가 보낸 출력 받아쓰기입니다. 재현할 때 작품명과 들린 문장, 화면 문장을 함께 기록합니다. |

Live 해설은 Gemini가 보낸 음성으로 재생합니다. 탭 녹음 방식에서는 브라우저 음성 합성으로 답변을 읽습니다. 자세한 메시지 형식은 [API 문서](docs/api.md)에 있습니다.

## 콘텐츠와 관람 기록

- [국내 작품 CSV](data/artworks.csv)에는 작품 11점, [비교 작품 CSV](data/comparisons.csv)에는 검증된 비교쌍 21건이 있습니다. [영문 비교 작품 CSV](data/comparisons_EN.csv)는 관람 화면의 비교 작품 정보에 사용합니다. 근거, 출처, 콘텐츠 수정 절차는 [콘텐츠 DB 안내](data/DB_GUIDE.md)를 참고하세요.
- 카메라 프레임과 음성은 처리에 사용하며 기본적으로 저장하지 않습니다. 세션은 서버 메모리에 보관합니다.
- 관람 집계 기록은 기본적으로 꺼져 있습니다. 팀 리허설 집계가 필요하면 `.env`에 `LIVE_VISIT_LOG=team`과 `LIVE_VISIT_SOURCE_KIND=team_rehearsal`을 설정합니다.
- 운영 화면 `http://127.0.0.1:8000/admin`은 인증이 없으므로 터널을 닫고 서버 컴퓨터에서 엽니다. 대시보드, 질문 라벨, 작품 켜기·끄기를 확인할 수 있습니다. 서버를 다시 시작한 뒤에도 제외할 작품은 `LIVE_OFF_ARTWORKS`에 지정합니다.

## 개발과 검증

| 위치 | 내용 |
| --- | --- |
| `server/live/`, `static/live/` | Gemini Live 중계, 관람 상태, 음성 재생과 자막 |
| `server/pre_live/`, `static/pre_live/` | 탭 녹음과 요청·응답 방식의 대화 |
| `static/`, `static/pointing/` | 모바일 관람 화면과 손가락 감지 |
| `data/`, `tools/`, `tests/` | 작품·비교 DB, 콘텐츠 검사와 인식 도구, 테스트 |
| `glasses/`, `archive/` | 글라스 앱과 조사 기록, 종료한 실험과 이전 문서 |

콘텐츠 변경 후에는 CSV 검사를 실행합니다. 화면과 Live 연결 흐름은 Node.js 테스트로 확인할 수 있습니다.

```bash
uv run --extra recognition python -m tools.check_content
node tests/test_app_mic_toggle.mjs
node tests/live/test_live_conversation.mjs
```

[개발계획서](docs/개발계획서.md) · [역할 가이드](docs/역할_가이드.md) · [진행 상황](docs/진행상황.md) · [아이폰 테스트](docs/FE1/FE1_아이폰_시험.md) · [안드로이드 테스트](docs/FE1/FE1_안드로이드_시험.md) · [이전 실험과 경로](archive/README.md)
