# SBML 롤링페이퍼

랩 사람들에게 받은 편지를 사람별로 모아, QR 코드 하나로 열리는 한 장짜리
롤링페이퍼 페이지로 만들어 주는 저장소입니다.

```
letters/<받는 사람>/*.txt   →   docs/r/<토큰>/index.html   →   QR
```

## 편지 추가하기

1. 받는 사람 폴더 안에 `.txt` 파일을 하나 만듭니다. 파일 하나 = 편지 한 통.
2. 파일 이름은 `<받는사람>_<보낸사람>.txt` 입니다. 뒷부분이 페이지에 보낸이로 표시됩니다.

```
letters/
├── Jonas/
│   ├── Jonas_성해찬.txt       → 보낸이: 성해찬
│   ├── Jonas_02_Minji.txt     → 보낸이: Minji   (번호는 정렬용, 표시 안 됨)
│   └── Jonas_익명.txt         → 보낸이: 익명
└── Christian/
    └── Christian_Anna.txt     → 보낸이: Anna
```

정렬은 파일 이름 순입니다. 순서를 지정하고 싶으면 `Jonas_01_이름.txt` 처럼
받는 사람 이름 뒤에 번호를 넣으세요.

보낸 사람 이름을 파일 안에 적고 싶으면 첫 줄에 `From:` 을 쓰면 됩니다.
(이 줄은 본문에서 빠집니다.)

```
From: 김연구

형, 1년 동안 고생 많았어요.
...
```

- 인코딩은 UTF-8 권장(cp949 도 읽습니다).
- 줄바꿈과 들여쓰기는 페이지에 그대로 보입니다.
- 빈 파일은 건너뜁니다.

받는 사람을 추가하려면 `letters/` 아래에 폴더만 새로 만들고 다시 빌드하면 됩니다.
QR 은 **받는 사람 한 명당 한 개** 생성됩니다(편지 수와 무관).

## 빌드

```bash
python3 build.py
```

별도 패키지 설치가 필요 없습니다(표준 라이브러리만 사용).

푸시 전에 결과만 확인하고 싶으면:

```bash
./preview.sh          # 빌드 + 열어볼 파일 경로 출력
./preview.sh serve    # 빌드 + http://localhost:8765/
```

생성물:

| 경로 | 내용 |
|---|---|
| `docs/r/<토큰>/index.html` | 사람별 롤링페이퍼 페이지 (GitHub Pages 가 서빙) |
| `dist/qr/<이름>.png` / `.svg` | 사람별 QR 이미지 |
| `dist/print.html` | 이름 + QR 카드 인쇄용 페이지 (브라우저에서 인쇄 → PDF) |

빌드 후 커밋/푸시하면 1분쯤 뒤에 페이지가 올라갑니다.

```bash
git add -A && git commit -m "편지 추가" && git push
```

## 주소와 토큰

각 사람의 페이지 주소에는 `recipients.json` 에 저장된 12자리 랜덤 토큰이 들어갑니다.
토큰은 한 번 정해지면 다시 빌드해도 바뀌지 않으므로, 이미 나눠준 QR 이 계속 동작합니다.

> `recipients.json` 을 지우면 토큰이 새로 발급되어 **기존 QR 이 모두 무효가 됩니다.**

주소나 제목을 바꾸려면 `site.json` 을 고치세요.

```json
{
  "base_url": "https://haechansung.github.io/SBML_rolling_paper",
  "title": "SBML 롤링페이퍼",
  "subtitle": ""
}
```

## 공개 범위에 대해

저장소가 public 이라 **GitHub 에서 저장소를 직접 열어 보면 편지 내용이 보입니다.**
페이지 주소 자체는 랜덤 토큰이라 추측해서 들어올 수는 없고, 목록 페이지(`docs/index.html`)
에도 사람 목록을 띄우지 않으며 검색엔진 수집도 막아 두었습니다(`noindex`).

## 설정 (최초 1회)

GitHub 저장소 → Settings → Pages → Source: `Deploy from a branch`,
Branch: `main` / 폴더 `/docs` 로 지정합니다.

## 구성

| 파일 | 역할 |
|---|---|
| `build.py` | txt 수집 → 페이지·QR 생성 |
| `preview.sh` | 빌드 후 로컬에서 바로 확인 |
| `qrgen.py` | 의존성 없는 QR 코드 생성기 (byte 모드, EC 레벨 M, 버전 1–10) |
| `site.json` | 사이트 주소·제목 |
| `recipients.json` | 받는 사람별 토큰 (지우지 마세요) |
