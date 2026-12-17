#!/usr/bin/env bash
# 빌드한 뒤 바로 열어볼 수 있는 경로를 출력합니다.
#   ./preview.sh          빌드 + 경로 출력
#   ./preview.sh serve    빌드 + 로컬 서버(8765 포트)
set -e
cd "$(dirname "$0")"

python3 build.py
echo
echo "── 브라우저에서 열기 ─────────────────────────────"
python3 - <<'PY'
import json, pathlib
root = pathlib.Path(__file__).resolve().parent if "__file__" in dir() else pathlib.Path(".").resolve()
rec = json.load(open("recipients.json"))
for name, info in rec.items():
    p = (pathlib.Path("docs/r") / info["token"] / "index.html").resolve()
    n = len(list((pathlib.Path("letters") / name).glob("*.txt")))
    print(f"  {name:<10} 편지 {n:>2}통   file://{p}")
print(f"  {'인쇄용 카드':<10}          file://{pathlib.Path('dist/print.html').resolve()}")
PY

if [ "$1" = "serve" ]; then
  echo
  echo "로컬 서버: http://localhost:8765/  (Ctrl+C 로 종료)"
  cd docs && python3 -m http.server 8765
fi
