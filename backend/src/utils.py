import pandas as pd
import numpy as np

def add_moving_average(df, windows=[5, 20, 60, 120]):
    """이동평균선(MA) 계산"""
    for window in windows:
        df[f'MA_{window}'] = df['Close'].rolling(window=window).mean()
    return df

def add_ema(df, spans=[5, 20, 60]):
    """지수이동평균선(EMA) 계산"""
    for span in spans:
        df[f'EMA_{span}'] = df['Close'].ewm(span=span, adjust=False).mean()
    return df

def add_rsi(df, period=14):
    """RSI(상대강도지수) 계산"""
    delta = df['Close'].diff(1)
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()

    rs = gain / loss
    df[f'RSI_{period}'] = 100 - (100 / (1 + rs))
    
    # 데이터가 부족해 NaN인 경우 50(중립)으로 채움
    df[f'RSI_{period}'] = df[f'RSI_{period}'].fillna(50)
    return df

def add_macd(df, short=12, long=26, signal=9):
    """MACD(이동평균수렴확산) 계산"""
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

def add_stochastic_slow(df, k_period=14, d_period=3):
    """스토캐스틱 슬로우 계산"""
    low_min = df['Low'].rolling(window=k_period).min()
    high_max = df['High'].rolling(window=k_period).max()
    
    # Fast %K
    fast_k = ((df['Close'] - low_min) / (high_max - low_min)) * 100
    
    # Slow %K = Fast %K의 d_period 이동평균
    df['STOCH_K'] = fast_k.rolling(window=d_period).mean()
    # Slow %D = Slow %K의 d_period 이동평균
    df['STOCH_D'] = df['STOCH_K'].rolling(window=d_period).mean()
    return df

def add_all_indicators(df):
    """모든 보조지표 한 번에 추가"""
    if df is None or df.empty:
        return None
    
    df = add_moving_average(df)
    df = add_ema(df)
    df = add_rsi(df)
    df = add_macd(df)
    df = add_bollinger_bands(df)
    df = add_stochastic_slow(df)
    
    return df


# ═══════════════════════════════════════
#  Buy/Sell 시그널 생성
# ═══════════════════════════════════════

def _crossover(series_a, series_b):
    """series_a가 series_b를 상향 돌파하는 지점 (True/False Series)"""
    return (series_a > series_b) & (series_a.shift(1) <= series_b.shift(1))

def _crossunder(series_a, series_b):
    """series_a가 series_b를 하향 돌파하는 지점"""
    return (series_a < series_b) & (series_a.shift(1) >= series_b.shift(1))


def generate_signals(df):
    """
    5가지 기술적 지표 기반 Buy/Sell 시그널 생성.
    Returns: list[dict] — 각 항목: { date, type, indicator, price, reason }
    """
    if df is None or df.empty:
        return []

    signals = []
    dates = df['Date'].astype(str).values
    closes = df['Close'].values

    # 1. RSI — 과매도 탈출 = Buy, 과매수 탈출 = Sell
    if 'RSI_14' in df.columns:
        rsi = df['RSI_14']
        rsi_prev = rsi.shift(1)
        for i in range(1, len(df)):
            if pd.notna(rsi.iloc[i]) and pd.notna(rsi_prev.iloc[i]):
                # 과매도 구간(30 이하)에서 상승 돌파
                if rsi_prev.iloc[i] <= 30 and rsi.iloc[i] > 30:
                    signals.append({
                        'date': dates[i], 'type': 'buy', 'indicator': 'RSI',
                        'price': float(closes[i]), 'reason': '과매도 탈출 (RSI > 30)'
                    })
                # 과매수 구간(70 이상)에서 하락 돌파
                if rsi_prev.iloc[i] >= 70 and rsi.iloc[i] < 70:
                    signals.append({
                        'date': dates[i], 'type': 'sell', 'indicator': 'RSI',
                        'price': float(closes[i]), 'reason': '과매수 탈출 (RSI < 70)'
                    })

    # 2. 볼린저 밴드 — 하단 터치 = Buy, 상단 터치 = Sell
    if 'BB_Upper' in df.columns and 'BB_Lower' in df.columns:
        for i in range(1, len(df)):
            bb_lower = df['BB_Lower'].iloc[i]
            bb_upper = df['BB_Upper'].iloc[i]
            if pd.notna(bb_lower) and pd.notna(bb_upper):
                # 하단 밴드 이하로 내려갔다가 반등
                if closes[i-1] <= bb_lower and closes[i] > bb_lower:
                    signals.append({
                        'date': dates[i], 'type': 'buy', 'indicator': 'BB',
                        'price': float(closes[i]), 'reason': '볼린저 하단 반등'
                    })
                # 상단 밴드 이상으로 올랐다가 하락
                if closes[i-1] >= bb_upper and closes[i] < bb_upper:
                    signals.append({
                        'date': dates[i], 'type': 'sell', 'indicator': 'BB',
                        'price': float(closes[i]), 'reason': '볼린저 상단 이탈'
                    })

    # 3. MACD — 골든크로스 = Buy, 데드크로스 = Sell
    if 'MACD' in df.columns and 'MACD_Signal' in df.columns:
        macd = df['MACD']
        macd_sig = df['MACD_Signal']
        cross_up = _crossover(macd, macd_sig)
        cross_down = _crossunder(macd, macd_sig)
        for i in range(1, len(df)):
            if cross_up.iloc[i]:
                signals.append({
                    'date': dates[i], 'type': 'buy', 'indicator': 'MACD',
                    'price': float(closes[i]), 'reason': 'MACD 골든크로스'
                })
            if cross_down.iloc[i]:
                signals.append({
                    'date': dates[i], 'type': 'sell', 'indicator': 'MACD',
                    'price': float(closes[i]), 'reason': 'MACD 데드크로스'
                })

    # 4. 스토캐스틱 슬로우 — 침체권(%K<20) 탈출 = Buy, 과열권(%K>80) 이탈 = Sell
    if 'STOCH_K' in df.columns and 'STOCH_D' in df.columns:
        stoch_k = df['STOCH_K']
        stoch_d = df['STOCH_D']
        cross_up = _crossover(stoch_k, stoch_d)
        cross_down = _crossunder(stoch_k, stoch_d)
        for i in range(1, len(df)):
            if pd.notna(stoch_k.iloc[i]) and pd.notna(stoch_d.iloc[i]):
                # 과매도 구간에서 %K가 %D 상향 돌파
                if cross_up.iloc[i] and stoch_k.iloc[i] < 30:
                    signals.append({
                        'date': dates[i], 'type': 'buy', 'indicator': 'STOCH',
                        'price': float(closes[i]), 'reason': '스토캐스틱 침체권 골든크로스'
                    })
                # 과매수 구간에서 %K가 %D 하향 돌파
                if cross_down.iloc[i] and stoch_k.iloc[i] > 70:
                    signals.append({
                        'date': dates[i], 'type': 'sell', 'indicator': 'STOCH',
                        'price': float(closes[i]), 'reason': '스토캐스틱 과열권 데드크로스'
                    })

    # 5. EMA — 20일 EMA 상향 돌파 = Buy, 하향 돌파 = Sell
    if 'EMA_20' in df.columns:
        ema20 = df['EMA_20']
        close_series = df['Close']
        cross_up = _crossover(close_series, ema20)
        cross_down = _crossunder(close_series, ema20)
        for i in range(1, len(df)):
            if cross_up.iloc[i]:
                signals.append({
                    'date': dates[i], 'type': 'buy', 'indicator': 'EMA',
                    'price': float(closes[i]), 'reason': 'EMA20 상향 돌파'
                })
            if cross_down.iloc[i]:
                signals.append({
                    'date': dates[i], 'type': 'sell', 'indicator': 'EMA',
                    'price': float(closes[i]), 'reason': 'EMA20 하향 돌파'
                })

    return signals


if __name__ == "__main__":
    import sys
    import os
    
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.data_loader import get_daily_ohlcv

    print("[테스트] 삼성전자 데이터 요청 중...")
    df = get_daily_ohlcv("005930")
    
    if df is not None:
        print("[테스트] 보조지표 계산 중...")
        df = add_all_indicators(df)
        
        print("\n[결과 확인] 최신 5일치 데이터 (주요 지표만)")
        cols = ['Date', 'Close', 'MA_5', 'MA_20', 'RSI_14', 'MACD', 'MACD_Signal']
        print(df[cols].tail())

        print("\n[시그널 테스트]")
        signals = generate_signals(df)
        print(f"총 {len(signals)}건의 시그널 발생")
        for s in signals[-10:]:
            print(f"  {s['date']} | {s['type'].upper():4s} | {s['indicator']:5s} | {s['reason']}")
