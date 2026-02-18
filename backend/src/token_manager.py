import os
import yaml
import requests
import time
from datetime import datetime, timedelta

# ---------------------------------------------------------
# 1. 경로 설정 (현재 파일 기준 backend 폴더 탐색)
# ---------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, 'config.yaml')
TOKEN_DATA_PATH = os.path.join(BASE_DIR, 'token_data.yaml')

# [핵심] 메모리 캐싱 변수
_cached_token = None
_cached_expiry = None

def load_config():
    """설정 파일 로드"""
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(f"[오류] 설정 파일 없음: {CONFIG_PATH}")
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def save_token_data(data):
    """토큰 데이터 저장 (파일 + 메모리)"""
    global _cached_token, _cached_expiry
    
    with open(TOKEN_DATA_PATH, 'w', encoding='utf-8') as f:
        yaml.dump(data, f)
    
    # 메모리 갱신
    _cached_token = data.get('access_token')
    _cached_expiry = data.get('token_expired')

def load_token_data():
    """저장된 토큰 데이터 로드 (YAML)"""
    if not os.path.exists(TOKEN_DATA_PATH):
        return None
    try:
        with open(TOKEN_DATA_PATH, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except:
        return None

def get_access_token():
    """
    접근 토큰 획득 (메모리 -> 파일 -> 신규 발급 순)
    """
    global _cached_token, _cached_expiry
    
    now = datetime.now()
    now_str = now.strftime('%Y-%m-%d %H:%M:%S')

    # -----------------------------------------------------
    # 1단계: 메모리 캐시 확인 (가장 빠름, 로그 없음)
    # -----------------------------------------------------
    if _cached_token and _cached_expiry:
        if now_str < _cached_expiry:
            return _cached_token

    # -----------------------------------------------------
    # 2단계: YAML 파일 확인
    # -----------------------------------------------------
    token_data = load_token_data()
    if token_data:
        token_value = token_data.get('access_token')
        token_expired = token_data.get('token_expired')
        
        if token_value and token_expired:
            if now_str < token_expired:
                # 메모리에 올리고 반환 (최초 1회만 알림)
                _cached_token = token_value
                _cached_expiry = token_expired
                print(f"[알림] 토큰 로드 완료 (만료: {token_expired})")
                return token_value

    # -----------------------------------------------------
    # 3단계: 신규 발급 요청 (API 호출)
    # -----------------------------------------------------
    config = load_config()
    is_mock = config.get('Mock', True)
    url_base = "https://openapivts.koreainvestment.com:29443" if is_mock else "https://openapi.koreainvestment.com:9443"
    
    print(f"[알림] 신규 토큰 발급 시도... (Target: {'모의' if is_mock else '실전'})")
    
    headers = {"content-type": "application/json"}
    body = {
        "grant_type": "client_credentials",
        "appkey": config['my_app'],
        "appsecret": config['my_sec']
    }
    
    url = f"{url_base}/oauth2/tokenP"
    res = requests.post(url, headers=headers, json=body)
    
    if res.status_code == 200:
        data = res.json()
        access_token = data['access_token']
        
        # 만료 시간 추출 (키 이름 유연하게 대응)
        expired_at = data.get('token_expired') or data.get('access_token_token_expired')
        if not expired_at:
            expired_at = (now + timedelta(hours=23)).strftime('%Y-%m-%d %H:%M:%S')

        # 저장 및 메모리 갱신
        save_data = {
            'access_token': access_token,
            'token_expired': expired_at,
            'token_type': data.get('token_type', 'Bearer')
        }
        save_token_data(save_data)
        print(f"[성공] 신규 토큰 발급 완료 (만료: {expired_at})")
        return access_token
    else:
        print(f"[오류 상세] {res.text}")
        raise Exception(f"[오류] 토큰 발급 실패: {res.status_code}")


# ---------------------------------------------------------
# WebSocket approval_key 발급
# ---------------------------------------------------------
_cached_approval_key = None

def get_approval_key():
    """WebSocket 구독용 approval_key 발급"""
    global _cached_approval_key

    if _cached_approval_key:
        return _cached_approval_key

    config = load_config()
    is_mock = config.get('Mock', True)
    url_base = "https://openapivts.koreainvestment.com:29443" if is_mock else "https://openapi.koreainvestment.com:9443"

    print("[알림] WebSocket approval_key 발급 시도...")

    url = f"{url_base}/oauth2/Approval"
    body = {
        "grant_type": "client_credentials",
        "appkey": config['my_app'],
        "secretkey": config['my_sec']
    }

    res = requests.post(url, json=body)
    if res.status_code == 200:
        data = res.json()
        _cached_approval_key = data.get('approval_key')
        print(f"[성공] WebSocket approval_key 발급 완료")
        return _cached_approval_key
    else:
        print(f"[오류 상세] {res.text}")
        raise Exception(f"[오류] approval_key 발급 실패: {res.status_code}")

if __name__ == "__main__":
    # 테스트 실행
    print("--- 토큰 관리자 테스트 ---")
    t1 = get_access_token()
    print(f"1회차: {t1[:10]}...")
    
    # 2회차 호출 시에는 로그가 찍히지 않아야 함 (메모리 캐시 작동)
    t2 = get_access_token()
    print(f"2회차: {t2[:10]}... (로그 없이 즉시 반환되어야 함)")