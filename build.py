#!/usr/bin/env python3
"""letters/ 의 txt 들을 사람별 롤링페이퍼 페이지와 QR 로 변환합니다.

사용법:
    python3 build.py

동작:
    letters/<받는사람>/*.txt   ->  docs/r/<토큰>/index.html
                              ->  dist/qr/<받는사람>.png / .svg
                              ->  dist/print.html  (인쇄용 QR 카드)

토큰은 recipients.json 에 저장되어 재빌드해도 바뀌지 않습니다.
"""

import html
import json
import re
import secrets
import shutil
from pathlib import Path

import qrgen

ROOT = Path(__file__).resolve().parent
LETTERS = ROOT / "letters"
DOCS = ROOT / "docs"
DIST = ROOT / "dist"
SITE_FILE = ROOT / "site.json"
RECIPIENTS_FILE = ROOT / "recipients.json"

DEFAULT_SITE = {
    "base_url": "https://haechansung.github.io/SBML_rolling_paper",
    "title": "SBML 롤링페이퍼",
    "subtitle": "",
}

SENDER_RE = re.compile(r"^\s*(?:from|From|FROM|보낸이|보낸사람)\s*[:：]\s*(.+?)\s*$")
ORDER_PREFIX_RE = re.compile(r"^\d+[-_.\s]+")


# ---------------------------------------------------------------- 자료 읽기
def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(default, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return json.loads(json.dumps(default))


def read_text(path):
    data = path.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def sender_from_filename(stem, recipient):
    """'Jonas_김철수' -> '김철수'. 받는 사람 접두사와 정렬용 번호를 떼어냅니다."""
    name = stem
    for sep in ("_", "-", " "):
        prefix = recipient + sep
        if name.lower().startswith(prefix.lower()):
            name = name[len(prefix):]
            break
    name = ORDER_PREFIX_RE.sub("", name).strip()
    return name or stem


def parse_letter(path, recipient):
    """txt 한 장 -> (보낸이, 본문).

    첫 줄이 'From: 이름' 이면 그걸 보낸이로 쓰고,
    아니면 파일 이름(`<받는사람>_<보낸사람>.txt`)에서 보낸이를 뽑습니다.
    """
    raw = read_text(path).replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")

    sender = None
    idx = 0
    while idx < len(lines) and not lines[idx].strip():
        idx += 1
    if idx < len(lines):
        m = SENDER_RE.match(lines[idx])
        if m:
            sender = m.group(1)
            idx += 1
            if idx < len(lines) and set(lines[idx].strip()) <= {"-", "=", "─"} and lines[idx].strip():
                idx += 1

    if sender is None:
        sender = sender_from_filename(path.stem, recipient)
        idx = 0

    body = "\n".join(lines[idx:]).strip("\n")
    return sender, body


def collect():
    """recipients.json 을 letters/ 폴더와 동기화하고 목록을 돌려줍니다."""
    recipients = load_json(RECIPIENTS_FILE, {})
    LETTERS.mkdir(exist_ok=True)

    for d in sorted(p for p in LETTERS.iterdir() if p.is_dir()):
        if d.name not in recipients:
            recipients[d.name] = {"token": secrets.token_hex(6)}
    for name, info in recipients.items():
        info.setdefault("token", secrets.token_hex(6))
        (LETTERS / name).mkdir(exist_ok=True)

    RECIPIENTS_FILE.write_text(
        json.dumps(recipients, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    out = []
    for name, info in recipients.items():
        files = sorted((LETTERS / name).glob("*.txt"), key=lambda p: p.name)
        letters = []
        for f in files:
            sender, body = parse_letter(f, name)
            if body.strip():
                letters.append({"sender": sender, "body": body, "file": f.name})
        out.append({"name": name, "token": info["token"], "letters": letters})
    return out


# ---------------------------------------------------------------- 페이지
BASE_CSS = """
:root{
  --bg:#f7f7f5; --card:#ffffff; --fg:#1a1a1a; --muted:#8a8a85;
  --line:#e8e8e3; --accent:#2f6f5f;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#121313; --card:#1b1c1c; --fg:#ececea; --muted:#8e908d;
    --line:#2a2b2b; --accent:#7fc0ab;
  }
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--bg); color:var(--fg);
  font-family:system-ui,-apple-system,"Segoe UI","Apple SD Gothic Neo",
              "Noto Sans KR","Malgun Gothic",sans-serif;
  line-height:1.75; -webkit-font-smoothing:antialiased;
}
.wrap{max-width:660px;margin:0 auto;padding:72px 16px 96px}
header{margin-bottom:48px}
.eyebrow{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 14px}
h1{font-size:30px;line-height:1.3;font-weight:650;margin:0 0 10px;letter-spacing:-.01em}
h1 .to{color:var(--muted);font-weight:450;font-size:20px;margin-left:4px}
.count{color:var(--muted);font-size:14px;margin:0}
.rule{height:1px;background:var(--line);border:0;margin:40px 0}
.letter{
  background:var(--card); border:1px solid var(--line); border-radius:14px;
  padding:28px 26px 22px; margin:0 0 18px;
  animation:rise .5s ease both;
}
.letter .body{white-space:pre-wrap;word-break:break-word;font-size:16px;margin:0}
.letter .from{
  margin:22px 0 0;padding-top:14px;border-top:1px solid var(--line);
  text-align:right;font-size:14px;color:var(--muted);
}
.letter .from b{color:var(--accent);font-weight:600}
footer{margin-top:56px;text-align:center;color:var(--muted);font-size:13px}
.empty{color:var(--muted);text-align:center;padding:64px 0}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.letter{animation:none}}
@media print{
  body{background:#fff}
  .letter{break-inside:avoid;animation:none;border-color:#ddd}
}
"""


def page_html(person, site):
    name = html.escape(person["name"])
    letters = person["letters"]

    if letters:
        cards = []
        for i, l in enumerate(letters):
            body = html.escape(l["body"])
            sender = html.escape(l["sender"])
            cards.append(
                f'<article class="letter" style="animation-delay:{i * 0.06:.2f}s">'
                f'<p class="body">{body}</p>'
                f'<p class="from">— <b>{sender}</b></p>'
                f"</article>")
        content = "\n".join(cards)
        count = f'<p class="count">편지 {len(letters)}통</p>'
    else:
        content = '<p class="empty">아직 도착한 편지가 없어요.</p>'
        count = ""

    title = html.escape(site["title"])
    sub = html.escape(site.get("subtitle", ""))
    footer = f"<footer>{title}{' · ' + sub if sub else ''}</footer>"

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{name}님께 — {title}</title>
<style>{BASE_CSS}</style>
</head>
<body>
<div class="wrap">
  <header>
    <p class="eyebrow">Rolling Paper</p>
    <h1>{name}<span class="to">님께</span></h1>
    {count}
  </header>
  <hr class="rule">
  {content}
  {footer}
</div>
</body>
</html>
"""


INDEX_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{title}</title>
<style>{css}
.wrap{{text-align:center;padding-top:120px}}
</style>
</head>
<body>
<div class="wrap">
  <p class="eyebrow">Rolling Paper</p>
  <h1>{title}</h1>
  <p class="count">각자에게 전달된 QR 코드로만 열 수 있어요.</p>
</div>
</body>
</html>
"""


# ---------------------------------------------------------------- QR / 인쇄
PRINT_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — QR 카드</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f3f3f1;color:#1a1a1a;
  font-family:system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
.sheet{{max-width:900px;margin:0 auto;padding:40px 24px;
  display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:24px}}
.card{{background:#fff;border:1px solid #e3e3de;border-radius:16px;
  padding:32px 24px;text-align:center}}
.card .eyebrow{{font-size:11px;letter-spacing:.18em;text-transform:uppercase;
  color:#9a9a95;margin:0 0 12px}}
.card h2{{font-size:24px;margin:0 0 4px;font-weight:650}}
.card .sub{{font-size:13px;color:#8a8a85;margin:0 0 20px}}
.card svg{{width:200px;height:200px;display:block;margin:0 auto}}
.card .url{{font-size:10px;color:#b0b0aa;word-break:break-all;margin:16px 0 0}}
@media print{{
  body{{background:#fff}}
  .sheet{{max-width:none;padding:12mm;gap:12mm}}
  .card{{break-inside:avoid;border-color:#ccc}}
}}
</style>
</head>
<body>
<div class="sheet">
{cards}
</div>
</body>
</html>
"""


def build():
    site = load_json(SITE_FILE, DEFAULT_SITE)
    base = site["base_url"].rstrip("/")
    people = collect()

    # docs/ 재생성
    if (DOCS / "r").exists():
        shutil.rmtree(DOCS / "r")
    (DOCS / "r").mkdir(parents=True, exist_ok=True)
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "index.html").write_text(
        INDEX_HTML.format(title=html.escape(site["title"]), css=BASE_CSS), encoding="utf-8")

    qr_dir = DIST / "qr"
    if qr_dir.exists():
        shutil.rmtree(qr_dir)
    qr_dir.mkdir(parents=True, exist_ok=True)

    cards = []
    print(f"기준 주소: {base}\n")
    for p in people:
        url = f"{base}/r/{p['token']}/"
        out = DOCS / "r" / p["token"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(page_html(p, site), encoding="utf-8")

        matrix = qrgen.encode(url)
        qrgen.to_png(matrix, qr_dir / f"{p['name']}.png", scale=10, border=4)
        (qr_dir / f"{p['name']}.svg").write_text(qrgen.to_svg(matrix), encoding="utf-8")

        cards.append(
            '<div class="card">'
            '<p class="eyebrow">Rolling Paper</p>'
            f'<h2>{html.escape(p["name"])}</h2>'
            '<p class="sub">QR을 찍으면 편지가 열려요</p>'
            f'{qrgen.to_svg(matrix, border=2)}'
            f'<p class="url">{html.escape(url)}</p>'
            "</div>")

        print(f"  {p['name']:<10} 편지 {len(p['letters']):>2}통   {url}")

    (DIST / "print.html").write_text(
        PRINT_HTML.format(title=html.escape(site["title"]), cards="\n".join(cards)),
        encoding="utf-8")

    print(f"\n완료: docs/ 페이지 {len(people)}개, dist/qr/ 이미지, dist/print.html")


if __name__ == "__main__":
    build()
