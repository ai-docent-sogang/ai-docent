"""운영 화면 설명표(static/admin.js)가 라벨·덩이·대상 분류와 어긋나지 않는지 본다 (담당 FE1).

실행: PYTHONPATH=. uv run python tests/test_admin_help.py

라벨을 더하거나 빼면 admin.js의 LABEL_HELP도 고쳐야 한다. 한쪽만 바뀌면 이 시험이 깨진다.
admin.js는 document가 없으면 DOM 부분을 건너뛰므로 node로 가져와 표의 키만 꺼낸다.
"""
import json
import subprocess
import sys
from pathlib import Path

from server import focus_catalog
from server.question_labels import GROUPS, LABELS

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
const a = await import(process.argv[1]);
console.log(JSON.stringify({label: a.LABEL_HELP, group: a.GROUP_HELP, focus: a.FOCUS_L1_HELP, names: a.GROUP_NAMES}));
"""

out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, (ROOT / "static" / "admin.js").as_uri()],
                     capture_output=True, text=True, check=True).stdout
tables = json.loads(out)
failures = []


def check(name, ok, detail=""):
    print(("ok  " if ok else "FAIL") + f" {name}" + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


expected = {"label": list(LABELS), "group": list(GROUPS), "focus": list(focus_catalog.current()["L1"])}
for kind, keys in expected.items():
    have = list(tables[kind])
    check(f"{kind} 설명표의 키가 정의와 같다(빠짐·남음 없음)", sorted(have) == sorted(keys),
          f"빠짐 {sorted(set(keys) - set(have))}, 남음 {sorted(set(have) - set(keys))}")
    for key, help in tables[kind].items():
        fields = ("desc", "example") if kind == "group" else ("name", "desc", "example")
        check(f"{kind}:{key}에 {'·'.join(fields)}가 있다", all(str(help.get(f, "")).strip() for f in fields))
check("덩이 이름표와 설명표의 키가 같다", sorted(tables["names"]) == sorted(GROUPS))
check("L1 설명표가 focus_catalog.L1과 같은 순서다", list(tables["focus"]) == list(focus_catalog.L1))

# 밝은 테마 글꼴은 팀 규칙대로 라이선스·출처 URL·확인일·크레딧을 옆에 적어 둔다.
fonts = ROOT / "static" / "fonts"
readme = (fonts / "README.md").read_text(encoding="utf-8") if (fonts / "README.md").exists() else ""
check("Pretendard 글꼴 파일과 OFL 라이선스가 있다",
      (fonts / "PretendardVariable.woff2").exists() and "Open Font License" in
      (fonts / "Pretendard-LICENSE.txt").read_text(encoding="utf-8"))
check("글꼴 README에 출처 URL·버전·확인일·크레딧이 있다",
      all(x in readme for x in ("https://github.com/orioncactus/pretendard", "v1.3.9", "확인일", "Kil Hyung-jin")))
html = (ROOT / "static" / "admin.html").read_text(encoding="utf-8")
check("어두운 테마(기본)는 내려받는 글꼴 이름과 겹치지 않는다",
      'font-family: "AdminPretendard"' in html and "/static/fonts/PretendardVariable.woff2" in html)

print(f"\n{'실패 ' + str(len(failures)) + '건' if failures else '모두 통과'}")
sys.exit(1 if failures else 0)
