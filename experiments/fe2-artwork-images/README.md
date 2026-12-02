# FE2 해외 비교 작품 이미지 수집 실험

- 기준: `main`의 `8705e98d5334c4ba7de48d652df05c18896008d6` (비교쌍 21건).
- 수집·확인일: 2026-11-30 (한국 기준).
- 브랜치: `exp/fe2-artwork-images`.
- **실험 브랜치의 실제 앱에 이미지 연결 완료.** 기존 서비스 CSV와 작품·비교쌍 선정은 유지한다. main에는 반영하지 않는다.
- 한국 작품 11점도 Drive에서 받아 원본 SHA-256을 기존 demo_manifest와 대조했다. 앱에서는 비율을 유지해 최대 1400px로 축소한 JPEG를 쓴다. 원본을 자르거나 색을 바꾸지 않았다.
- 공식 공개 이미지 12건(메트 11건 CC0 + 뒤러 1건 CC BY-SA 4.0), Commons 대체 후보 3건, 이미지 보류 6건. 총 JPG 15장.

## 실제 앱에서 시험하기

```bash
git fetch origin
git switch exp/fe2-artwork-images
uv sync --frozen
uv run uvicorn server.app:app --host 0.0.0.0 --port 8000
```

평소처럼 앱을 시작한다. 작품이 인식되면 관람 화면에 한국 작품 사진이 뜨고, AI가 비교 작품을 보고하면 해외 작품과 나란히 표시된다. 작품명 칩을 누르면 상세 화면에서도 같은 사진과 출처를 볼 수 있다. 기존 Live와 요청·응답 경로 모두 같은 작품/비교 ID로 이미지 목록을 조회한다.

- **Image settings → Show artwork images**: 실제 앱 안에서 사진을 끄고 켜며 비교한다. 화면의 기존 제목·링크 기능은 유지된다.
- **Include alternative image candidates**: Commons 후보 3건을 선택해서 표시한다. 기본은 꺼짐이다.
- 한국 작품 11점, 해외 공식 공개 이미지 12점이 기본 대상이다. 후보 포함 시 해외 15점이다. 보류 6건과 이미지 로딩 실패 시 소장처 링크를 표시한다.
- 이미지·출처는 별도 HTTP API가 전달한다. Gemini 지시문, 모델 및 Live 메시지 형식은 변경하지 않았다. 이미지 파일도 우리 서버에서 제공하므로 관람객이 Drive에 로그인할 필요가 없다.
- 실제 관람 중 카메라·마이크는 기존과 같이 HTTPS가 필요하다. 로컬 PC는 localhost로 시험할 수 있다.

## 수집 자료만 별도로 보기

이 브랜치를 받은 뒤 `experiments/fe2-artwork-images/review.html`을 브라우저로 연다. 별도 API 키와 서버 없이 로컬 사진과 정보를 볼 수 있다.

- 기본 화면은 공식 공개 이미지 12건만 표시한다.
- ‘사진 표시’를 껐다 켜며 동일한 작품 정보에서 사진 유무를 비교한다. 이 화면은 현행 앱 전체를 재현하지 않는다.
- ‘Commons 대체 후보 3건도 표시’를 켜면 브뤼헐 2점과 렘브란트 자화상을 함께 검토한다. 파일 설명의 Public domain 표기는 해당 제공자의 기록이며 기관 원본 이미지 허가와 구분한다. 렘브란트 사진에는 액자가 포함돼 있다.
- 나머지 6건은 제목과 소장처 링크만 제공한다. 별도 허락 또는 같은 작품의 명시적으로 사용 가능한 다른 재현 이미지를 확보할 수 있다. 다른 작품으로 대체하지 않는다.

## 파일

| 파일 | 내용 |
| --- | --- |
| `catalog.csv`, `catalog.json` | 비교쌍 21건을 현재 ID로 연결. 이미지 URL·로컬 경로·이용 조건·출처·확인일·크레딧·해시·크기·해상도·상태·남은 조치 |
| `domestic/`, `domestic_catalog.json` | 한국 11점 앱용 JPEG와 출처·이용 조건·원본/축소본 해시 |
| `images/` | 제공자가 공개한 원본 JPEG 15장. 크롭·색상 변경 없이 저장 (Commons는 제공된 1280px 썸네일) |
| `evidence/` | 메트 공식 API 14건의 필요한 필드, Commons 파일 설명 API 3건, 기관 정책 확인 메모 |
| `supplemental_sources.json` | 비메트 7건의 출처와 판단. 불확실한 부분은 후보·보류로 기록 |
| `summary.json` | 기준 커밋, 기존 비교 CSV 해시, 건수 |
| `build_catalog.py` | 저장된 근거로 목록·검토 화면을 재생성하고 ID·라이선스 필수값·이미지·해시·JPEG 무결성 확인. Python + Pillow 필요 |

```bash
python experiments/fe2-artwork-images/build_catalog.py
```

이 명령은 인터넷에서 새로 조사하지 않고 **2026-11-30에 저장한 근거**를 재사용한다. 새로운 자료를 수집하면 근거와 확인일도 함께 갱신해야 한다.

## 작품별 결과

| 비교쌍 | 작품 | 상태 |
| --- | --- | --- |
| `C_INWANG_CEZANNE` | Mont Sainte-Victoire | 공식 공개 이미지 확보 |
| `C_INWANG_HOKUSAI` | South Wind, Clear Sky (Red Fuji) | 공식 공개 이미지 확보 |
| `C_INWANG_SESSON` | Landscape with Rocky Precipice | 공식 공개 이미지 확보 |
| `C_KHD_BRUEGEL` | Peasant Wedding | Commons 대체 후보 (기본 미표시) |
| `C_KHD_HOKUSAI_SUMO` | The Sumo Wrestlers Wadagahara Jinshirō and Kachōzan Gorokichi | 공식 공개 이미지 확보 |
| `C_SEODANG_BRUEGEL` | Children's Games | Commons 대체 후보 (기본 미표시) |
| `C_KSH_DURER` | Self-Portrait with Fur-Trimmed Robe | 공식 공개 이미지 확보 |
| `C_KSH_REMBRANDT` | Self Portrait at the Age of 63 | Commons 대체 후보 (기본 미표시) |
| `C_SEHAN_SANSETSU_WANGZIYOU` | Wang Ziyou Visiting Dai Andao on a Snowy Evening | 공식 공개 이미지 확보 |
| `C_GANGSAN_WANG` | Streams and Mountains without End | 링크만 표시 / 이미지 보류 |
| `C_GANGSAN_WANGHUI_TOUR` | The Kangxi Emperor’s Southern Inspection Tour, Scroll Three: Ji’nan to Mount Tai | 공식 공개 이미지 확보 |
| `C_GANGSAN_SAKAI` | Six Jewel Rivers | 공식 공개 이미지 확보 |
| `C_CHUSEONG_IKE` | Autumn Landscape | 공식 공개 이미지 확보 |
| `C_BABY_UTAMARO` | Mother and Child | 공식 공개 이미지 확보 |
| `C_BABY_UTAMARO_MFA` | Mother Carrying Child on Her Back | 링크만 표시 / 이미지 보류 |
| `C_BABY_CASSATT` | Mother and Child (Baby Getting Up from His Nap) | 링크만 표시 / 이미지 보류 |
| `C_CHAEK_SOMERBY` | Trompe l'oeil Painting | 링크만 표시 / 이미지 보류 |
| `C_DOGS_OUDRY` | La lice et ses petits (Hound and Her Puppies) | 링크만 표시 / 이미지 보류 |
| `C_DOGS_ROSETSU` | Puppies in the Snow | 공식 공개 이미지 확보 |
| `C_CHOCHUNG_QI` | Insects and Plants (leaf f) | 링크만 표시 / 이미지 보류 |
| `C_CHOCHUNG_MERIAN_CAPERS` | Study of Capers, Gorse, and a Beetle | 공식 공개 이미지 확보 |

## 이미지 보류 6건의 이유

- 왕원기 `857205`, 카사트 `10400`, 치바이스 `36276`: 메트 API의 `isPublicDomain=false`, 공개 이미지 주소 공란. 작품 페이지도 이미지 다운로드를 제공하지 않는다. 오래된 작품이라는 이유만으로 사진을 CC0로 취급하지 않았다. 치바이스는 DB가 특정한 leaf f와 실제 이미지의 일치도 확인해야 한다.
- 보스턴 우타마로 `206585`: 작품 페이지를 연구 도구로 열 수 없었다. 기관 정책에 공개 재배포를 허용하는 이미지 라이선스를 확인하지 못해 보류했다. 작품 식별과 권리 확인이 남는다.
- Somerby `GUSN-3094`: 작품 페이지와 이미지 링크는 확인했으나, 출처/기증자 정보는 이미지 이용 허락이 아니다. 기관의 복제·게시 허락 절차 확인이 필요하다.
- Oudry `03630000162`: 프랑스 문화부 POP가 사진 권리자와 허가 필요 조건을 명시한다. 텍스트 메타데이터 공개를 이미지 자유 이용으로 해석하지 않았다.

## 출처·이용 조건

- 메트: <https://www.metmuseum.org/policies/terms-and-conditions> (각 작품별 API 근거는 `evidence/숫자.json`).
- 뒤러 작품별 표시: <https://www.sammlung.pinakothek.de/en/artwork/Qlx2QpQ4Xq>. 정책: <https://www.sammlung.pinakothek.de/en/usage>. CC BY-SA 4.0, 기관 크레딧과 원본 출처·라이선스를 표시하며 수정 시 변경 내역과 동일조건을 적용한다. 이미지 라이선스가 앱 전체 코드를 자동으로 동일 라이선스로 바꾸는 것으로 설명하지 않는다.
- Commons 대체 후보: `catalog.csv`의 개별 파일 설명 페이지. CC0와 Public Domain Mark는 구분해서 기록한다. 기관 정책과 해당 파일 설명의 차이 및 이용 지역 조건을 검토한 뒤 실서비스 포함 여부를 결정한다.
- 런던 기관 이미지: <https://www.nationalgallery.org.uk/documentation/ngacuk/licences> (CC BY-NC-ND 4.0). 수집한 Commons 사진의 제공 출처와 구분한다.
- KHM: <https://shop.khm.at/en/general-terms-and-conditions>. 작품 페이지 직접 조회는 HTTP 403으로 실패. 대신 찾은 Commons 후보를 기관의 승인 이미지라고 표시하지 않는다.
- MFA: <https://www.mfa.org/collections/mfa-images/web-use-and-gallery-photography>.
- Historic New England: <https://www.historicnewengland.org/explore/reproductions/> 및 개별 작품 페이지.
- Oudry: <https://pop.culture.gouv.fr/notice/joconde/03630000162>.

## 현행과 비교 후 결정할 항목

1. 같은 비교쌍을 같은 휴대폰에서 보고, 사진 없이 링크만 있는 경우와 사진을 함께 보는 경우를 비교한다.
2. 비교 내용을 이해하기 쉬운지, 화면 가독성·스크롤·로딩 시간이 감상을 방해하지 않는지 기록한다.
3. 긴 두루마리·병풍·액자가 포함된 사진의 실제 표시 방식을 확인한다. 이미지를 임의로 자르지 않은 상태에서 먼저 평가한다.
4. Commons 후보 3건은 이미지 출처와 품질을 따로 판단한다. 미확인 6건은 빈 썸네일 대신 제목·소장처 링크가 적절한지 본다.
5. 결과를 보고 이미지 포함 범위와 앱 구현 여부를 결정한다. 이 브랜치를 main에 병합하는 작업은 포함하지 않는다.

## 검증 범위

21건 ID 연결, 공식 API objectID 일치, 이미지 URL/출처/조건/크레딧 필수값, 저장 파일 SHA-256 및 JPEG 디코딩, 15장 접촉표 육안 확인까지 수행했다. 실제 앱 이미지 API(한국 11점·비교 21건·JPEG 26개)의 해시와 후보 선택 경계를 검증했다. 390×844 Chromium에서 앱 시작 → 모의 Live 작품/비교 이벤트 → 사진 로드·상세·후보 선택·사진 끄기/켜기·보류 링크·멈춤·관람 종료를 확인했다. 실제 Gemini와 아이폰·현장 네트워크 시험은 아직 하지 않았다.

실행한 검사: `uv run python tests/test_artwork_images.py`, `node tests/test_artwork_images.mjs`, `node tests/test_app_mic_toggle.mjs`, 기존 Live 플레이어·대화 검사, `tests/test_artwork_images_browser.mjs`. 기존 운영 API 검사에서는 34개 중 1개가 실패했는데, 변경 전부터 `relay.comparisons == 20`을 고정 검사하는 줄에 현재 DB 21건이 들어가 생기는 불일치다. 이미지 변경과 무관하며 이 실험에서는 수정하지 않았다.
