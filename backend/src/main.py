# backend/src/main.py

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sys
import os
import json
import pandas as pd
import numpy as np
import math

# 1. 경로 설정
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from data_loader import get_daily_ohlcv, get_current_price, get_overseas_daily_ohlcv, get_minute_ohlcv, get_overseas_minute_ohlcv
from utils import add_all_indicators, generate_signals
from stock_list import search_stocks, load_stock_list, refresh_stock_list, get_stock_market
from exchange_rate import get_exchange_rate

app = FastAPI()

# 2. CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 경로 상수 ──
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAVORITES_PATH = os.path.join(BASE_DIR, 'favorites.json')


# ── Pydantic 모델 ──
class FavoriteItem(BaseModel):
    code: str
    name: str


# ── 유틸 ──
def clean_json_data(obj):
    """NaN, inf, -inf → None 변환"""
    if isinstance(obj, list):
        return [clean_json_data(v) for v in obj]
    elif isinstance(obj, dict):
        return {k: clean_json_data(v) for k, v in obj.items()}
    elif isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
    return obj


def _load_favorites() -> list[dict]:
    if not os.path.exists(FAVORITES_PATH):
        return []
    try:
        with open(FAVORITES_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def _save_favorites(data: list[dict]):
    with open(FAVORITES_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ── 앱 시작 시 종목 리스트 프리로드 ──
@app.on_event("startup")
async def startup_event():
    load_stock_list()


# ══════════════════════════════════════
#  API 엔드포인트
# ══════════════════════════════════════

@app.get("/")
def read_root():
    return {"status": "HEDGJE Backend is running!"}


# ── 종목 검색 ──
@app.get("/api/search")
def api_search(q: str = "", market: str = "", limit: int = 15):
    results = search_stocks(q, market=market, limit=limit)
    return results


# ── 종목 데이터 갱신 ──
@app.post("/api/stocks/refresh")
def api_refresh_stocks():
    stocks = refresh_stock_list()
    return {"message": "갱신 완료", "count": len(stocks)}


# ── 환율 조회 ──
@app.get("/api/exchange-rate")
def api_exchange_rate():
    return get_exchange_rate()


# ── 즐겨찾기 CRUD ──
@app.get("/api/favorites")
def get_favorites():
    return _load_favorites()


@app.post("/api/favorites")
def add_favorite(item: FavoriteItem):
    favorites = _load_favorites()
    if any(f["code"] == item.code for f in favorites):
        return {"message": "이미 존재합니다.", "favorites": favorites}
    favorites.append({"code": item.code, "name": item.name})
    _save_favorites(favorites)
    return {"message": "추가 완료", "favorites": favorites}


@app.delete("/api/favorites/{code}")
def remove_favorite(code: str):
    favorites = _load_favorites()
    favorites = [f for f in favorites if f["code"] != code]
    _save_favorites(favorites)
    return {"message": "삭제 완료", "favorites": favorites}


# ── 현재가 조회 (폴링용) ──
def _is_domestic(code: str) -> bool:
    return len(code) == 6 and code.isdigit()

MARKET_TO_EXCD = {
    "NASDAQ": "NAS", "NYSE": "NYS", "AMEX": "AMS",
    "상해A": "SHS", "심천A": "SZS", "도쿄": "TSE",
    "홍콩": "HKS", "하노이": "HNX", "호치민": "HSX",
}

@app.get("/api/price/{code}")
def get_price(code: str):
    if not _is_domestic(code):
        raise HTTPException(status_code=400, detail="해외 종목 현재가 폴링은 아직 지원되지 않습니다.")
    result = get_current_price(code)
    if not result:
        raise HTTPException(status_code=404, detail="현재가 조회 실패")
    return result


PERIOD_TO_GUBN = {"D": "0", "W": "1", "M": "2", "Y": "2"}

# ── 차트 데이터 ──
@app.get("/api/chart/{code}")
def get_chart_data(code: str, days: int = 365, period: str = "D", minute: int | None = None):
    try:
        # 분봉 요청 (국내 전용)
        if minute is not None:
            if _is_domestic(code):
                df = get_minute_ohlcv(code, minute=minute)
            else:
                market = get_stock_market(code)
                if not market:
                    raise HTTPException(status_code=404, detail=f"종목({code})의 시장 정보를 찾을 수 없습니다.")
                excd = MARKET_TO_EXCD.get(market)
                if not excd:
                    raise HTTPException(status_code=400, detail=f"시장({market})은 아직 지원되지 않습니다.")
                df = get_overseas_minute_ohlcv(code, excd, minute=minute)
            if df is None or df.empty:
                raise HTTPException(status_code=404, detail="분봉 데이터가 없습니다 (장 운영 시간에 조회하세요).")
            # 분봉은 MA 없이 바로 반환
            df['Date'] = df['Date'].astype(str)
            raw_result = df.to_dict(orient="records")
            return {"code": code, "count": len(raw_result), "data": clean_json_data(raw_result)}

        # 일/주/월/년봉
        if _is_domestic(code):
            effective_period = period if period in ('D','W','M') else 'M'  # Y는 월봉으로 대체
            print(f"[요청] {code} - {days}일 {period}봉 데이터 로딩 중...")
            df = get_daily_ohlcv(code, days=days, period=effective_period)
        else:
            market = get_stock_market(code)
            if not market:
                raise HTTPException(status_code=404, detail=f"종목({code})의 시장 정보를 찾을 수 없습니다.")
            excd = MARKET_TO_EXCD.get(market)
            if not excd:
                raise HTTPException(status_code=400, detail=f"시장({market})은 아직 지원되지 않습니다.")
            gubn = PERIOD_TO_GUBN.get(period, "0")
            df = get_overseas_daily_ohlcv(code, excd, days=days, gubn=gubn)

        if df is None or df.empty:
            raise HTTPException(status_code=404, detail="데이터를 찾을 수 없습니다.")

        df = add_all_indicators(df)

        # 시그널 생성 (일봉/주봉/월봉용)
        signals = generate_signals(df)

        df['Date'] = pd.to_datetime(df['Date']).dt.strftime('%Y-%m-%d')

        raw_result = df.to_dict(orient="records")
        cleaned_result = clean_json_data(raw_result)

        print(f"[성공] {code} 데이터 전송 준비 완료 ({len(cleaned_result)}건, 시그널 {len(signals)}건)")
        return {
            "code": code,
            "count": len(cleaned_result),
            "data": cleaned_result,
            "signals": clean_json_data(signals)
        }

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[에러] {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)