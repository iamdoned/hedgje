# backend/src/exchange_rate.py
"""USD/KRW 환율 조회 (캐시 포함)"""

import requests
import time
from datetime import datetime

# ── 메모리 캐시 ──
_cached_rate: float | None = None
_cached_at: float = 0
CACHE_TTL = 6 * 3600  # 6시간

# 기본 환율 (API 실패 시 폴백)
FALLBACK_RATE = 1450.0


def _fetch_from_open_api() -> float | None:
    """frankfurter.app (ECB 기반 무료 공개 API) 에서 USD→KRW 환율 조회"""
    try:
        res = requests.get(
            "https://api.frankfurter.app/latest",
            params={"from": "USD", "to": "KRW"},
            timeout=5,
        )
        if res.status_code == 200:
            data = res.json()
            rate = data.get("rates", {}).get("KRW")
            if rate:
                return float(rate)
    except Exception as e:
        print(f"[환율] frankfurter API 실패: {e}")
    return None


def _fetch_from_exchangerate_api() -> float | None:
    """exchangerate.host (무료 공개 API, 백업)"""
    try:
        res = requests.get(
            "https://open.er-api.com/v6/latest/USD",
            timeout=5,
        )
        if res.status_code == 200:
            data = res.json()
            rate = data.get("rates", {}).get("KRW")
            if rate:
                return float(rate)
    except Exception as e:
        print(f"[환율] er-api 실패: {e}")
    return None


def get_exchange_rate() -> dict:
    """
    USD/KRW 환율을 반환합니다.
    캐시 TTL(6시간) 내에는 캐시된 값을 반환합니다.
    """
    global _cached_rate, _cached_at

    now = time.time()

    # 캐시 유효
    if _cached_rate is not None and (now - _cached_at) < CACHE_TTL:
        return {
            "usd_krw": _cached_rate,
            "updated_at": datetime.fromtimestamp(_cached_at).strftime("%Y-%m-%d %H:%M:%S"),
            "source": "cache",
        }

    # 1차: frankfurter
    rate = _fetch_from_open_api()

    # 2차: er-api
    if rate is None:
        rate = _fetch_from_exchangerate_api()

    # 3차: 폴백
    if rate is None:
        rate = _cached_rate or FALLBACK_RATE
        print(f"[환율] 모든 API 실패, 폴백 환율 사용: {rate}")
        return {
            "usd_krw": rate,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": "fallback",
        }

    # 캐시 갱신
    _cached_rate = rate
    _cached_at = now
    print(f"[환율] 갱신 완료: 1 USD = {rate} KRW")

    return {
        "usd_krw": rate,
        "updated_at": datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S"),
        "source": "api",
    }
