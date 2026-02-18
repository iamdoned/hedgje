"""
KIS 공식 마스터 파일 기반 종합 종목 리스트 관리
- 국내주식 (KOSPI / KOSDAQ)
- 해외주식 (나스닥/뉴욕/아멕스/상해/심천/도쿄/홍콩/하노이/호치민)
- 채권
"""
import os
import json
import urllib.request
import ssl
import zipfile
import tempfile
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(BASE_DIR, "stock_codes.json")
DOWNLOAD_BASE = "https://new.real.download.dws.co.kr/common/master"

_stock_list: list[dict] = []

# 해외 시장 코드 → 표시명 매핑
OVERSEAS_MARKETS = {
    "nas": "NASDAQ",
    "nys": "NYSE",
    "ams": "AMEX",
    "shs": "상해A",
    "szs": "심천A",
    "tse": "도쿄",
    "hks": "홍콩",
    "hnx": "하노이",
    "hsx": "호치민",
}


# ═══════════════════════════════════════
#  다운로드 / 파싱 유틸
# ═══════════════════════════════════════

def _download_and_extract(url: str, tmp_dir: str, expected_file: str) -> str | None:
    """ZIP 다운로드 → 압축 해제 → 파일 경로 반환"""
    try:
        ssl._create_default_https_context = ssl._create_unverified_context
        zip_path = os.path.join(tmp_dir, "download.zip")
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmp_dir)
        # 예상 파일명 확인
        path = os.path.join(tmp_dir, expected_file)
        if os.path.exists(path):
            return path
        # 폴백: zip 아닌 첫 번째 파일
        for f in os.listdir(tmp_dir):
            full = os.path.join(tmp_dir, f)
            if os.path.isfile(full) and not f.endswith(".zip"):
                return full
        return None
    except Exception as e:
        print(f"  [경고] 다운로드 실패 ({url}): {e}")
        return None


# ── 국내주식 (KOSPI / KOSDAQ) ──

def _parse_domestic_master(file_path: str, market: str) -> list[dict]:
    """고정길이 mst 파일 파싱 (cp949)"""
    stocks = []
    try:
        with open(file_path, "r", encoding="cp949") as f:
            for row in f:
                if len(row) < 230:
                    continue
                rf1 = row[: len(row) - 228]
                code = rf1[0:9].rstrip()
                name = rf1[21:].strip()
                if len(code) == 6 and code.isdigit():
                    stocks.append({"code": code, "name": name, "market": market, "type": "stock"})
    except Exception as e:
        print(f"  [경고] {market} 파싱 실패: {e}")
    return stocks


def _download_domestic() -> list[dict]:
    all_stocks = []
    for market, fname in [("KOSPI", "kospi_code"), ("KOSDAQ", "kosdaq_code")]:
        with tempfile.TemporaryDirectory() as tmp:
            url = f"{DOWNLOAD_BASE}/{fname}.mst.zip"
            print(f"  [{market}] 마스터 다운로드 중...")
            path = _download_and_extract(url, tmp, f"{fname}.mst")
            if path:
                stocks = _parse_domestic_master(path, market)
                print(f"  [{market}] {len(stocks)}종목 파싱 완료")
                all_stocks.extend(stocks)
    return all_stocks


# ── 해외주식 ──

def _download_overseas() -> list[dict]:
    all_stocks = []
    for val, market_name in OVERSEAS_MARKETS.items():
        with tempfile.TemporaryDirectory() as tmp:
            url = f"{DOWNLOAD_BASE}/{val}mst.cod.zip"
            print(f"  [{market_name}] 마스터 다운로드 중...")
            path = _download_and_extract(url, tmp, f"{val}mst.cod")
            if not path:
                continue
            try:
                df = pd.read_table(path, sep="\t", encoding="cp949", header=None, dtype=str)
                count = 0
                for _, row in df.iterrows():
                    if len(row) < 8:
                        continue
                    symbol = str(row.iloc[4]).strip() if pd.notna(row.iloc[4]) else ""
                    kr_name = str(row.iloc[6]).strip() if pd.notna(row.iloc[6]) else ""
                    en_name = str(row.iloc[7]).strip() if pd.notna(row.iloc[7]) else ""
                    name = kr_name if kr_name and kr_name != "nan" else en_name
                    if symbol and name:
                        all_stocks.append({
                            "code": symbol,
                            "name": name,
                            "market": market_name,
                            "type": "stock",
                        })
                        count += 1
                print(f"  [{market_name}] {count}종목 파싱 완료")
            except Exception as e:
                print(f"  [경고] {market_name} 파싱 실패: {e}")
    return all_stocks


# ── 채권 ──

def _download_bonds() -> list[dict]:
    stocks = []
    with tempfile.TemporaryDirectory() as tmp:
        url = f"{DOWNLOAD_BASE}/bond_code.mst.zip"
        print("  [채권] 마스터 다운로드 중...")
        path = _download_and_extract(url, tmp, "bond_code.mst")
        if not path:
            return stocks
        try:
            with open(path, "r", encoding="cp949") as f:
                for row in f:
                    row = row.strip()
                    if len(row) < 42:
                        continue
                    stnd_iscd = row[4:16].strip()
                    sname = row[16:-26].rstrip()
                    if stnd_iscd and sname:
                        stocks.append({
                            "code": stnd_iscd,
                            "name": sname,
                            "market": "채권",
                            "type": "bond",
                        })
            print(f"  [채권] {len(stocks)}종목 파싱 완료")
        except Exception as e:
            print(f"  [경고] 채권 파싱 실패: {e}")
    return stocks


# ═══════════════════════════════════════
#  폴백 리스트
# ═══════════════════════════════════════

def _get_fallback() -> list[dict]:
    """다운로드 실패 시 주요 종목 폴백"""
    return [
        {"code": "005930", "name": "삼성전자", "market": "KOSPI", "type": "stock"},
        {"code": "000660", "name": "SK하이닉스", "market": "KOSPI", "type": "stock"},
        {"code": "373220", "name": "LG에너지솔루션", "market": "KOSPI", "type": "stock"},
        {"code": "207940", "name": "삼성바이오로직스", "market": "KOSPI", "type": "stock"},
        {"code": "005380", "name": "현대자동차", "market": "KOSPI", "type": "stock"},
        {"code": "006400", "name": "삼성SDI", "market": "KOSPI", "type": "stock"},
        {"code": "051910", "name": "LG화학", "market": "KOSPI", "type": "stock"},
        {"code": "035420", "name": "NAVER", "market": "KOSPI", "type": "stock"},
        {"code": "000270", "name": "기아", "market": "KOSPI", "type": "stock"},
        {"code": "005490", "name": "POSCO홀딩스", "market": "KOSPI", "type": "stock"},
        {"code": "035720", "name": "카카오", "market": "KOSPI", "type": "stock"},
        {"code": "068270", "name": "셀트리온", "market": "KOSPI", "type": "stock"},
        {"code": "105560", "name": "KB금융", "market": "KOSPI", "type": "stock"},
        {"code": "055550", "name": "신한지주", "market": "KOSPI", "type": "stock"},
        {"code": "066570", "name": "LG전자", "market": "KOSPI", "type": "stock"},
        {"code": "034730", "name": "SK", "market": "KOSPI", "type": "stock"},
        {"code": "247540", "name": "에코프로비엠", "market": "KOSDAQ", "type": "stock"},
        {"code": "086520", "name": "에코프로", "market": "KOSDAQ", "type": "stock"},
        {"code": "196170", "name": "알테오젠", "market": "KOSDAQ", "type": "stock"},
        {"code": "352820", "name": "하이브", "market": "KOSDAQ", "type": "stock"},
        {"code": "AAPL", "name": "애플", "market": "NASDAQ", "type": "stock"},
        {"code": "MSFT", "name": "마이크로소프트", "market": "NASDAQ", "type": "stock"},
        {"code": "GOOGL", "name": "알파벳", "market": "NASDAQ", "type": "stock"},
        {"code": "AMZN", "name": "아마존닷컴", "market": "NASDAQ", "type": "stock"},
        {"code": "NVDA", "name": "엔비디아", "market": "NASDAQ", "type": "stock"},
        {"code": "TSLA", "name": "테슬라", "market": "NASDAQ", "type": "stock"},
        {"code": "META", "name": "메타플랫폼스", "market": "NASDAQ", "type": "stock"},
    ]


# ═══════════════════════════════════════
#  메인 로드 / 검색 API
# ═══════════════════════════════════════

def _download_all() -> list[dict]:
    """전체 마스터 데이터 다운로드"""
    print("[종목] ── 한투 공식 마스터 파일 다운로드 시작 ──")
    all_stocks = []
    all_stocks.extend(_download_domestic())
    all_stocks.extend(_download_overseas())
    all_stocks.extend(_download_bonds())
    print(f"[종목] ── 총 {len(all_stocks)}종목 다운로드 완료 ──")
    return all_stocks


def load_stock_list() -> list[dict]:
    """종목 리스트 로드 (메모리 → JSON 캐시 → 다운로드 → 폴백)"""
    global _stock_list

    if _stock_list:
        return _stock_list

    # 1. JSON 캐시
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached:
                _stock_list = cached
                print(f"[종목] 캐시 로드 완료 ({len(cached)}종목)")
                return _stock_list
        except Exception:
            pass

    # 2. 한투 마스터 다운로드
    downloaded = _download_all()
    if downloaded:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(downloaded, f, ensure_ascii=False)
        _stock_list = downloaded
        return _stock_list

    # 3. 폴백
    _stock_list = _get_fallback()
    print(f"[종목] 폴백 리스트 사용 ({len(_stock_list)}종목)")
    return _stock_list


def refresh_stock_list() -> list[dict]:
    """캐시 삭제 후 재다운로드"""
    global _stock_list
    _stock_list = []
    if os.path.exists(CACHE_PATH):
        os.remove(CACHE_PATH)
    return load_stock_list()


# ── 초성 추출 유틸 ──
_CHOSUNG = [
    'ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ',
    'ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'
]

def _get_chosung(text: str) -> str:
    """한글 문자열에서 초성만 추출"""
    result = []
    for ch in text:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            result.append(_CHOSUNG[code // 588])
        else:
            result.append(ch)
    return ''.join(result)


def _is_chosung_only(text: str) -> bool:
    """문자열이 초성으로만 구성되어 있는지"""
    return all(ch in _CHOSUNG for ch in text)


# ── 한글-영문 별명 매핑 (주요 종목) ──
_ALIASES: dict[str, list[str]] = {
    "네이버": ["naver"],
    "카카오": ["kakao"],
    "삼성전자": ["samsung", "samsung electronics"],
    "현대자동차": ["hyundai", "hyundai motor"],
    "기아": ["kia"],
    "lg전자": ["lg electronics"],
    "sk하이닉스": ["sk hynix", "hynix"],
    "셀트리온": ["celltrion"],
    "포스코": ["posco"],
    "한화": ["hanwha"],
    "두산": ["doosan"],
    "cj": ["씨제이"],
    "애플": ["apple", "aapl"],
    "테슬라": ["tesla", "tsla"],
    "엔비디아": ["nvidia", "nvda"],
    "마이크로소프트": ["microsoft", "msft"],
    "아마존": ["amazon", "amzn"],
    "알파벳": ["alphabet", "google", "googl", "goog"],
    "메타": ["meta", "facebook"],
}

# 역방향도 구축
_REVERSE_ALIASES: dict[str, list[str]] = {}
for k, vs in _ALIASES.items():
    for v in vs:
        _REVERSE_ALIASES.setdefault(v.lower(), []).append(k.lower())


def search_stocks(query: str, market: str = "", limit: int = 15) -> list[dict]:
    """종목 검색 (퍼지: 이름/코드/초성/별명 매칭)"""
    stocks = load_stock_list()
    q = query.strip().lower()
    if not q:
        return []

    is_chosung = _is_chosung_only(q)

    # 별명 확장: 입력어의 번역 후보들
    alt_queries = set()
    alt_queries.add(q)
    # 정방향: "네이버" → ["naver"]
    if q in _ALIASES:
        alt_queries.update(v.lower() for v in _ALIASES[q])
    # 역방향: "naver" → ["네이버"]
    if q in _REVERSE_ALIASES:
        alt_queries.update(_REVERSE_ALIASES[q])

    exact_code = []    # 코드 정확 매칭
    prefix_name = []   # 이름 시작 매칭
    contains = []      # 부분 포함 매칭
    chosung_match = []  # 초성 매칭

    for stock in stocks:
        if market and stock.get("market", "").lower() != market.lower():
            continue

        name_lower = stock["name"].lower()
        code_lower = stock["code"].lower()

        # 코드 정확 매칭 (최우선)
        if code_lower == q:
            exact_code.append(stock)
            continue

        matched = False
        for aq in alt_queries:
            if aq in name_lower or aq in code_lower:
                if name_lower.startswith(aq) or code_lower.startswith(aq):
                    prefix_name.append(stock)
                else:
                    contains.append(stock)
                matched = True
                break

        if not matched and is_chosung:
            name_chosung = _get_chosung(stock["name"])
            if q in name_chosung:
                chosung_match.append(stock)

    results = exact_code + prefix_name + contains + chosung_match
    return results[:limit]


def get_stock_market(code: str) -> str | None:
    """종목코드의 시장 정보 반환"""
    stocks = load_stock_list()
    for stock in stocks:
        if stock["code"].upper() == code.upper():
            return stock.get("market", "")
    return None
