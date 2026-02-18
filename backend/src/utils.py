import pandas as pd
import numpy as np

def add_moving_average(df, windows=[5, 20, 60, 120]):
    """이동평균선(MA) 계산"""
    for window in windows:
        df[f'MA_{window}'] = df['Close'].rolling(window=window).mean()
    return df

def add_rsi(df, period=14):
    """RSI(상대강도지수) 계산"""
    delta = df['Close'].diff(1)
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()

    rs = gain / loss
    df[f'RSI_{period}'] = 100 - (100 / (1 + rs))
    
    # 데이터가 부족해 NaN인 경우 50(중립)으로 채움 (선택사항)
    df[f'RSI_{period}'] = df[f'RSI_{period}'].fillna(50)
    return df

def add_macd(df, short=12, long=26, signal=9):
    """MACD(이동평균수렴확산) 계산"""
    # MACD는 EMA(지수이동평균) 사용
    short_ema = df['Close'].ewm(span=short, adjust=False).mean()
    long_ema = df['Close'].ewm(span=long, adjust=False).mean()

    df['MACD'] = short_ema - long_ema
    df['MACD_Signal'] = df['MACD'].ewm(span=signal, adjust=False).mean()
    df['MACD_Oscillator'] = df['MACD'] - df['MACD_Signal']
    return df

def add_bollinger_bands(df, period=20, std_dev=2):
    """볼린저 밴드 계산"""
    df['BB_Mid'] = df['Close'].rolling(window=period).mean()
    std = df['Close'].rolling(window=period).std()
    
    df['BB_Upper'] = df['BB_Mid'] + (std * std_dev)
    df['BB_Lower'] = df['BB_Mid'] - (std * std_dev)
    return df

def add_all_indicators(df):
    """모든 보조지표 한 번에 추가"""
    if df is None or df.empty:
        return None
    
    df = add_moving_average(df)
    df = add_rsi(df)
    df = add_macd(df)
    df = add_bollinger_bands(df)
    
    # 결측치(NaN) 제거 (초반 데이터는 지표 계산 불가하므로)
    # df = df.dropna() 
    # -> 주의: 너무 많이 지워질 수 있으므로, 시각화 단계에서 처리하거나 0으로 대체.
    # 여기서는 계산된 값 그대로 둡니다.
    
    return df

if __name__ == "__main__":
    # 테스트를 위해 data_loader 사용
    import sys
    import os
    
    # 경로 설정 (src 패키지 인식)
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.data_loader import get_daily_ohlcv

    print("[테스트] 삼성전자 데이터 요청 중...")
    df = get_daily_ohlcv("005930") # 삼성전자
    
    if df is not None:
        print("[테스트] 보조지표 계산 중...")
        df = add_all_indicators(df)
        
        print("\n[결과 확인] 최신 5일치 데이터 (주요 지표만)")
        cols = ['Date', 'Close', 'MA_5', 'MA_20', 'RSI_14', 'MACD', 'MACD_Signal']
        print(df[cols].tail())
