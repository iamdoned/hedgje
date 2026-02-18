# hedgje
뇌동매매 방지 그래프 분석기. 헸제(hedgje)? 

> **뇌동매매 방지 차트 분석기** — 감정이 아닌 데이터로 판단하자.

한국투자증권 Open API 기반의 실시간 주식 차트 분석 도구입니다.  
국내·해외 주식의 분봉부터 년봉까지, 이동평균선과 거래량을 한눈에 확인할 수 있습니다.

---

## ✨ 주요 기능

| 기능 | 설명 |
|------|------|
| 📈 **캔들스틱 차트** | 일/주/월/년봉 + 분봉(1~60분, 국내 전용) |
| 📊 **이동평균선** | MA5 / MA20 / MA60 / MA120 자동 표시 |
| 📉 **거래량 히스토그램** | 상승/하락 색상 구분 |
| 🔍 **퍼지 검색** | 한글·영문·초성 검색 (예: "네이버", "ㅅㅅ", "tesla") |
| ⭐ **즐겨찾기** | 자주 보는 종목 저장/관리 |
| 🌍 **해외주식** | NASDAQ / NYSE / AMEX / 홍콩 / 도쿄 등 9개 시장 |
| 💱 **통화 토글** | ₩ ↔ $ 전환 |
| ⚡ **실시간 시세** | REST 폴링 기반 현재가 업데이트 (장중) |
| 🚀 **점진적 로딩** | 1년 먼저 표시 → 5년 백그라운드 로드 |

---

## 🏗️ 프로젝트 구조

```
hedgje/
├── backend/              # FastAPI 서버
│   ├── src/
│   │   ├── main.py           # API 엔드포인트 + WebSocket
│   │   ├── data_loader.py    # KIS API 호출 (일봉/분봉/해외)
│   │   ├── stock_list.py     # 종목 마스터 관리 + 퍼지 검색
│   │   ├── token_manager.py  # 인증 토큰 관리
│   │   ├── realtime_ws.py    # 실시간 시세 WebSocket
│   │   └── utils.py          # 기술적 지표 계산
│   ├── config.yaml.example   # 설정 파일 예시
│   └── pyproject.toml
├── frontend/             # React + Vite
│   └── src/
│       ├── App.tsx            # 메인 앱 (상태 관리, 데이터 로드)
│       ├── App.css            # 다크 테마 스타일
│       └── components/
│           ├── StockChart.tsx  # 캔들스틱 차트 (lightweight-charts)
│           ├── SearchBar.tsx   # 종목 검색 바
│           └── Favorites.tsx   # 즐겨찾기 패널
└── README.md
```

---

## 🚀 시작하기

### 사전 요구사항

- **Python** 3.11+
- **Node.js** 18+
- **한국투자증권 Open API** 앱 키 ([발급 안내](https://apiportal.koreainvestment.com/))
- [uv](https://docs.astral.sh/uv/) (Python 패키지 매니저)

### 1. 설정 파일 작성

```bash
cp backend/config.yaml.example backend/config.yaml
# config.yaml에 실제 앱 키/시크릿 입력
```

### 2. 백엔드 실행

```bash
cd backend
uv sync                                      # 의존성 설치
uv run uvicorn src.main:app --reload          # 서버 시작 (http://localhost:8000)
```

### 3. 프론트엔드 실행

```bash
cd frontend
npm install                                   # 의존성 설치
npm run dev                                   # 개발 서버 (http://localhost:5173)
```

브라우저에서 `http://localhost:5173` 접속 → 차트 확인!

---

## 📡 사용하는 KIS API

| TR ID | 용도 |
|-------|------|
| `FHKST03010100` | 국내주식 일/주/월봉 |
| `FHKST03010200` | 국내주식 당일 분봉 |
| `FHKUP03500100` | 국내주식 현재가 |
| `HHDFS76240000` | 해외주식 일/주/월봉 |

---

## ⚙️ 기술 스택

- **Backend**: Python · FastAPI
- **Frontend**: React · TypeScript · Vite · [Lightweight Charts](https://github.com/nickolaev/lightweight-charts-react)
- **Data**: 한국투자증권 Open API
- **Style**: 다크 테마 커스텀 CSS

---

## ⚠️ 주의사항

- `config.yaml`에는 API 키가 포함되어 있으므로 **절대 Git에 커밋하지 마세요**.
- 분봉 데이터는 **장 운영 시간(09:00~15:30)에만** 조회 가능합니다.
- 모의투자/실전투자 키가 다르므로 `Mock` 설정을 정확히 맞춰주세요.

---

## 📄 License

not defined yet
