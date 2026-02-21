import requests
import yaml
import os
import pandas as pd
from datetime import datetime, timedelta
import time

# 상대 경로 import 문제 방지
try:
    from . import token_manager
except ImportError:
    import token_manager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, 'config.yaml')

def load_config():
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def get_base_url(mock=True):
    if mock: return "https://openapivts.koreainvestment.com:29443"
    return "https://openapi.koreainvestment.com:9443"

def get_common_headers(tr_id):
    config = load_config()
    access_token = token_manager.get_access_token()
    return {
        "content-type": "application/json; charset=utf-8",
        "authorization": f"Bearer {access_token}",
        "appkey": config['my_app'],
        "appsecret": config['my_sec'],
        "tr_id": tr_id,
        "tr_cont": "",
        "custtype": "P"
    }

def get_daily_ohlcv(code, days=365, period="D"):
    config = load_config()
    base_url = get_base_url(config.get('Mock', True))
    tr_id = "FHKST03010100"
    path = "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
    url = f"{base_url}{path}"
    
    # [핵심 수정] 루프 시작 전에 헤더(토큰 포함)를 딱 한 번만 생성
    headers = get_common_headers(tr_id)
    
    target_start_dt = datetime.now() - timedelta(days=days)
    target_start_str = target_start_dt.strftime("%Y%m%d")
    current_end_str = datetime.now().strftime("%Y%m%d")
    
    all_items = []
    
    while True:
        # 이제 여기서 get_common_headers를 호출하지 않습니다.
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": code,
            "FID_INPUT_DATE_1": target_start_str,
            "FID_INPUT_DATE_2": current_end_str,
            "FID_PERIOD_DIV_CODE": period,
            "FID_ORG_ADJ_PRC": "0"
        }
        
        res = requests.get(url, headers=headers, params=params)
        # ... (이하 동일한 로직)
        if res.status_code != 200: break
        data = res.json()
        items = data.get('output2', [])
        if not items: break
        
        all_items.extend(items)
        temp_dates = sorted([x['stck_bsop_date'] for x in items])
        oldest_date_in_chunk = temp_dates[0]
        
        if oldest_date_in_chunk <= target_start_str: break
        if len(items) < 10: break
            
        oldest_dt = datetime.strptime(oldest_date_in_chunk, "%Y%m%d")
        current_end_str = (oldest_dt - timedelta(days=1)).strftime("%Y%m%d")
        time.sleep(0.1) # 속도 약간 개선

    # 데이터프레임 변환 및 정리
    df = pd.DataFrame(all_items)
    
    # 중복 제거 (페이징 과정에서 겹칠 수 있음)
    df = df.drop_duplicates(subset=['stck_bsop_date'])
    
    df = df[['stck_bsop_date', 'stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_clpr', 'acml_vol']]
    df.columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']
    
    df['Date'] = pd.to_datetime(df['Date'], format='%Y%m%d')
    numeric_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)
    
    # 최종 날짜 오름차순 정렬
    df = df.sort_values('Date').reset_index(drop=True)
    
    # 목표 기간보다 너무 많이 가져왔으면 자르기 (선택 사항)
    df = df[df['Date'] >= pd.to_datetime(target_start_str)]
    
    print(f"[성공] 총 {len(df)}건의 일봉 데이터 병합 완료.")
    return df


def get_current_price(code: str) -> dict | None:
    """국내주식 현재가 시세 조회 (FHKST01010100)"""
    config = load_config()
    base_url = get_base_url(config.get('Mock', True))
    tr_id = "FHKST01010100"
    path = "/uapi/domestic-stock/v1/quotations/inquire-price"
    url = f"{base_url}{path}"

    headers = get_common_headers(tr_id)
    params = {
        "FID_COND_MRKT_DIV_CODE": "J",
        "FID_INPUT_ISCD": code,
    }

    try:
        res = requests.get(url, headers=headers, params=params)
        if res.status_code != 200:
            return None

        output = res.json().get("output", {})
        if not output:
            return None

        return {
            "price": int(output.get("stck_prpr", 0)),
            "change": int(output.get("prdy_vrss", 0)),
            "change_rate": float(output.get("prdy_ctrt", 0)),
            "change_sign": output.get("prdy_vrss_sign", ""),
            "open": int(output.get("stck_oprc", 0)),
            "high": int(output.get("stck_hgpr", 0)),
            "low": int(output.get("stck_lwpr", 0)),
            "acc_volume": int(output.get("acml_vol", 0)),
        }
    except Exception as e:
        print(f"[경고] 현재가 조회 실패 ({code}): {e}")
        return None


def get_overseas_daily_ohlcv(code: str, excd: str, days: int = 365, gubn: str = "0"):
    """해외주식 기간별시세 조회 (HHDFS76240000). gubn: 0=일, 1=주, 2=월"""
    config = load_config()
    base_url = get_base_url(config.get('Mock', True))
    tr_id = "HHDFS76240000"
    path = "/uapi/overseas-price/v1/quotations/dailyprice"
    url = f"{base_url}{path}"

    headers = get_common_headers(tr_id)

    target_start_dt = datetime.now() - timedelta(days=days)
    target_start_str = target_start_dt.strftime("%Y%m%d")
    current_bymd = ""  # 빈 문자열 = 최신

    all_items = []

    print(f"[요청] 해외 {excd}:{code} - {days}일 데이터 로딩 중...")

    for _ in range(20):  # 최대 20 페이지
        params = {
            "AUTH": "",
            "EXCD": excd,
            "SYMB": code,
            "GUBN": gubn,   # 0=일, 1=주, 2=월
            "BYMD": current_bymd,
            "MODP": "0",   # 수정주가
        }

        res = requests.get(url, headers=headers, params=params)
        if res.status_code != 200:
            break

        data = res.json()
        items = data.get('output2', [])
        if not items:
            break

        all_items.extend(items)

        # output2 필드: xymd(날짜), clos(종가), open(시가), high(고가), low(저가), tvol(거래량)
        dates = sorted([x.get('xymd', '') for x in items if x.get('xymd')])
        if not dates:
            break
        oldest = dates[0]

        if oldest <= target_start_str:
            break
        if len(items) < 10:
            break

        oldest_dt = datetime.strptime(oldest, "%Y%m%d")
        current_bymd = (oldest_dt - timedelta(days=1)).strftime("%Y%m%d")
        time.sleep(0.1)

    if not all_items:
        return pd.DataFrame()

    df = pd.DataFrame(all_items)
    df = df.drop_duplicates(subset=['xymd'])

    # 빈 행 제거
    df = df[df['xymd'].astype(str).str.strip() != '']

    df = df[['xymd', 'open', 'high', 'low', 'clos', 'tvol']]
    df.columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']

    df['Date'] = pd.to_datetime(df['Date'], format='%Y%m%d')
    numeric_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

    df = df.sort_values('Date').reset_index(drop=True)
    df = df[df['Date'] >= pd.to_datetime(target_start_str)]

    print(f"[성공] 총 {len(df)}건의 해외 일봉 데이터 병합 완료.")
    return df


def get_minute_ohlcv(code: str, minute: int = 10):
    """국내주식 당일분봉 조회 (FHKST03010200). 당일 데이터만 제공."""
    config = load_config()
    base_url = get_base_url(config.get('Mock', True))
    tr_id = "FHKST03010200"
    path = "/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice"
    url = f"{base_url}{path}"
    headers = get_common_headers(tr_id)

    all_items = []
    fid_input_hour = "160000"  # 시작 시각 (15:30 이후)

    print(f"[요청] {code} 분봉({minute}분) 데이터 로딩 중...")

    for _ in range(30):  # 최대 30페이지 (장 전체 커버)
        params = {
            "FID_ETC_CLS_CODE": "",
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": code,
            "FID_INPUT_HOUR_1": fid_input_hour,
            "FID_PW_DATA_INCU_YN": "N",
        }

        res = requests.get(url, headers=headers, params=params)
        if res.status_code != 200:
            break

        data = res.json()
        items = data.get('output2', [])
        if not items:
            break

        all_items.extend(items)

        # 다음 페이지
        oldest_time = sorted([x.get('stck_cntg_hour', '') for x in items])[0]
        if not oldest_time or oldest_time <= "090000":
            break
        fid_input_hour = oldest_time
        time.sleep(0.05)

    if not all_items:
        return pd.DataFrame()

    df = pd.DataFrame(all_items)
    df = df.drop_duplicates(subset=['stck_cntg_hour'])

    # 필드: stck_cntg_hour(시각), stck_oprc(시가), stck_hgpr(고가), stck_lwpr(저가), stck_prpr(현재가), cntg_vol(거래량)
    needed = ['stck_bsop_date', 'stck_cntg_hour', 'stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_prpr', 'cntg_vol']
    for col in needed:
        if col not in df.columns:
            df[col] = ''

    df = df[needed]
    df.columns = ['Date', 'Time', 'Open', 'High', 'Low', 'Close', 'Volume']

    numeric_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

    # 시간 포맷: "HHMMSS" → "HH:MM"
    df['DateTime'] = df['Date'] + df['Time']
    df['DateTime'] = pd.to_datetime(df['DateTime'], format='%Y%m%d%H%M%S', errors='coerce')
    df = df.dropna(subset=['DateTime'])
    df['Date'] = df['DateTime'].dt.strftime('%Y-%m-%d %H:%M')
    df = df.drop(columns=['Time', 'DateTime'])

    # N분봉으로 집계
    if minute > 1:
        df['Bucket'] = pd.to_datetime(df['Date'], format='%Y-%m-%d %H:%M')
        df = df.set_index('Bucket')
        resampled = df.resample(f'{minute}min', label='left', closed='left').agg({
            'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'
        }).dropna()
        resampled['Date'] = resampled.index.strftime('%Y-%m-%d %H:%M')
        df = resampled.reset_index(drop=True)

    df = df.sort_values('Date').reset_index(drop=True)

    print(f"[성공] {code} 분봉 {len(df)}건 로딩 완료")
    return df


def get_overseas_minute_ohlcv(code: str, excd: str, minute: int = 10):
    """해외주식 분봉 조회 (HHDFS76950200). 당일 데이터만 제공."""
    config = load_config()
    base_url = get_base_url(config.get('Mock', True))
    tr_id = "HHDFS76950200"
    path = "/uapi/overseas-price/v1/quotations/inquire-time-itemchartprice"
    url = f"{base_url}{path}"
    headers = get_common_headers(tr_id)

    all_items = []
    next_key = ""

    print(f"[요청] 해외 {excd}:{code} 분봉({minute}분) 데이터 로딩 중...")

    # NMIN_LCLS_CD: "0"=1분
    for _ in range(30):
        params = {
            "AUTH": "",
            "EXCD": excd,
            "SYMB": code,
            "NMIN": "1",
            "PINC": "1" if next_key else "0",
            "NEXT": next_key,
            "NREC": "120",
            "FILL": "",
            "KEYB": next_key,
        }

        res = requests.get(url, headers=headers, params=params)
        if res.status_code != 200:
            break

        data = res.json()
        items = data.get('output2', [])
        if not items:
            break

        all_items.extend(items)

        # 연속 조회 키
        new_key = data.get('output1', {}).get('next_key', '')
        if not new_key or new_key == next_key:
            break
        next_key = new_key
        time.sleep(0.05)

    if not all_items:
        return pd.DataFrame()

    df = pd.DataFrame(all_items)

    # 필드: xymd(날짜), xhms(시각), open, high, low, last(종가), evol(거래량)
    needed_map = {
        'xymd': 'Date', 'xhms': 'Time',
        'open': 'Open', 'high': 'High', 'low': 'Low', 'last': 'Close', 'evol': 'Volume'
    }
    for col in needed_map:
        if col not in df.columns:
            df[col] = ''

    df = df[list(needed_map.keys())]
    df.columns = list(needed_map.values())
    df = df.drop_duplicates(subset=['Date', 'Time'])

    numeric_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

    # 시간 포맷: "YYYYMMDD" + "HHMMSS" → "YYYY-MM-DD HH:MM"
    df['DateTime'] = df['Date'].astype(str) + df['Time'].astype(str).str.zfill(6)
    df['DateTime'] = pd.to_datetime(df['DateTime'], format='%Y%m%d%H%M%S', errors='coerce')
    df = df.dropna(subset=['DateTime'])
    df['Date'] = df['DateTime'].dt.strftime('%Y-%m-%d %H:%M')
    df = df.drop(columns=['Time', 'DateTime'])

    # N분봉으로 집계
    if minute > 1:
        df['Bucket'] = pd.to_datetime(df['Date'], format='%Y-%m-%d %H:%M')
        df = df.set_index('Bucket')
        resampled = df.resample(f'{minute}min', label='left', closed='left').agg({
            'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'
        }).dropna()
        resampled['Date'] = resampled.index.strftime('%Y-%m-%d %H:%M')
        df = resampled.reset_index(drop=True)

    df = df.sort_values('Date').reset_index(drop=True)

    print(f"[성공] 해외 {excd}:{code} 분봉 {len(df)}건 로딩 완료")
    return df