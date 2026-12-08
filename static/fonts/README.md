# static/fonts

운영 화면(`static/admin.html`)의 밝은 테마에서만 쓰는 글꼴이다. 담당: FE1.
관내 망에서도 열려야 하므로 외부 CDN이 아니라 이 서버가 `/static/fonts/`로 직접 내준다.
어두운 테마(기본)는 이 글꼴을 쓰지 않는다.

| 파일 | 내용 |
|---|---|
| `PretendardVariable.woff2` | Pretendard Variable (가변 굵기 45–920), 원본 그대로 |
| `Pretendard-LICENSE.txt` | SIL Open Font License 1.1 전문 (배포 압축 파일의 `LICENSE.txt`) |

- 글꼴: Pretendard v1.3.9
- 만든 사람(크레딧): Kil Hyung-jin (길형진), Copyright (c) 2021, Reserved Font Name "Pretendard"
- 라이선스: SIL Open Font License 1.1 (웹 페이지에 넣어 배포 가능, 글꼴 파일 단독 판매 금지, 수정본에 예약 이름 사용 금지)
- 출처: https://github.com/orioncactus/pretendard/releases/tag/v1.3.9
  (`Pretendard-1.3.9.zip` 안의 `web/variable/woff2/PretendardVariable.woff2`)
- 확인일: 2026-12-08
- SHA-256: `9599f12fd42fc0bce1cd50b47a0c022e108d7aa64dd0d1bb0ed44f3282d900b4`

CSS에서는 `font-family: "AdminPretendard"`로 등록한다. 파일은 고치지 않았고 CSS 안의 등록 이름만 다르다.
어두운 테마의 글꼴 목록에 있는 "Pretendard Variable" 이름과 겹치지 않게 하기 위함이다.
