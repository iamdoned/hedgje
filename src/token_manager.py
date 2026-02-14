import yaml
import requests
import time
import os
from datetime import datetime

# 프로젝트 루트 경로 설정
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, 'config.yaml')
TOKEN_DATA_PATH = os.path.join(BASE_DIR, 'token_data.yaml')

def load_config():
    """설정 파일 로드"""
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(f"[오류] 설정 파일 없음: {CONFIG_PATH}")
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def save_token_data(data):
    """토큰 데이터 저장"""
    with open(TOKEN_DATA_PATH, 'w', encoding='utf-8') as f:
        yaml.dump(data, f)

def load_token_data():
    """저장된 토큰 데이터 로드"""
    if not os.path.exists(TOKEN_DATA_PATH):
        return None
    with open(TOKEN_DATA_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def get_access_token():
    config = load_config()
    
    # URL 설정
    if config.get('Mock', True):
        url_base = "https://openapivts.koreainvestment.com:29443" # 모의
    else:
        url_base = "https://openapi.koreainvestment.com:9443"    # 실전
        
    # 1. 기존 토큰 유효성 검사
    token_data = load_token_data()
    if token_data:
        token_value = token_data.get('access_token')
        token_expired = token_data.get('token_expired')
        
        if token_value and token_expired:
            now_dt = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            # 만료시간보다 현재시간이 작으면(이전이면) 재사용
            if now_dt < token_expired:
                print(f"[알림] 유효한 토큰이 이미 있습니다. (만료: {token_expired})")
                return token_value

    # 2. 신규 발급 요청
    print(f"[알림] 토큰 발급을 시도합니다... (Target: {'모의' if config.get('Mock') else '실전'})")
    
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
        
        # [핵심 수정] 키 이름이 다를 경우를 대비한 방어 로직
        access_token = data['access_token']
        
        # 키 이름 확인 (token_expired 또는 access_token_token_expired)
        if 'token_expired' in data:
            expired_at = data['token_expired']
        elif 'access_token_token_expired' in data:
            expired_at = data['access_token_token_expired']
        else:
            # 만약 둘 다 없으면 현재시간 + 23시간으로 강제 설정 (임시 방편)
            print(f"[경고] 만료시간 키를 찾을 수 없습니다. 응답 키: {data.keys()}")
            from datetime import timedelta
            expired_at = (datetime.now() + timedelta(hours=23)).strftime('%Y-%m-%d %H:%M:%S')

        # 저장
        save_data = {
            'access_token': access_token,
            'token_expired': expired_at,
            'token_type': data.get('token_type', 'Bearer')
        }
        save_token_data(save_data)
        print(f"[성공] 토큰 발급 및 저장 완료. (만료: {expired_at})")
        return access_token
    else:
        print(f"[오류 상세] {res.text}")
        raise Exception(f"[오류] 토큰 발급 실패: {res.status_code}")

if __name__ == "__main__":
    try:
        # 1분 제한 걸렸을 수 있으므로 예외처리 강화
        token = get_access_token()
        print(f"Token: {token[:10]}... (정상 확보)")
    except Exception as e:
        print(e)