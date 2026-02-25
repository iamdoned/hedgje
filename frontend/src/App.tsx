import { useState, useEffect, useCallback, useMemo } from 'react';
import './App.css';
import StockChart from './components/StockChart';
import SearchBar from './components/SearchBar';
import Favorites from './components/Favorites';
import type { ChartData, Signal } from './components/StockChart';
import type { RealtimePrice } from './components/StockChart';

interface StockItem {
  code: string;
  name: string;
}

const API_BASE = 'http://localhost:8000';

// ── 기간별 데이터 요청 일수 설정 ──
const PERIOD_CONFIG: Record<string, { initial: number; full: number }> = {
  D: { initial: 365, full: 1825 },
  W: { initial: 730, full: 3650 },
  M: { initial: 1825, full: 7300 },
  Y: { initial: 3650, full: 7300 },
};

function App() {
  const [chartData, setChartData] = useState<ChartData[]>([]);
  const [stockCode, setStockCode] = useState('005930');
  const [stockName, setStockName] = useState('삼성전자');
  const [favorites, setFavorites] = useState<StockItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<string>('일');
  const [realtimePrice, setRealtimePrice] = useState<RealtimePrice | null>(null);
  const [currency, setCurrency] = useState<'KRW' | 'USD'>('KRW');
  const [exchangeRate, setExchangeRate] = useState<number>(1450);
  const [isMinuteMode, setIsMinuteMode] = useState(false);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [activeIndicators, setActiveIndicators] = useState<string[]>([]);

  const isDomestic = /^\d{6}$/.test(stockCode);

  // ── 환율 적용 가격 변환 ──
  const convertPrice = useCallback((price: number): number => {
    if (isDomestic && currency === 'USD') return price / exchangeRate;
    if (!isDomestic && currency === 'KRW') return price * exchangeRate;
    return price;
  }, [isDomestic, currency, exchangeRate]);

  // ── 환율 적용된 차트 데이터 ──
  const convertedChartData = useMemo((): ChartData[] => {
    // 변환 불필요 (국내→KRW 또는 해외→USD)
    if ((isDomestic && currency === 'KRW') || (!isDomestic && currency === 'USD')) {
      return chartData;
    }
    return chartData.map(d => ({
      ...d,
      open: convertPrice(d.open),
      high: convertPrice(d.high),
      low: convertPrice(d.low),
      close: convertPrice(d.close),
      ma5: d.ma5 != null ? convertPrice(d.ma5) : null,
      ma20: d.ma20 != null ? convertPrice(d.ma20) : null,
      ma60: d.ma60 != null ? convertPrice(d.ma60) : null,
      ma120: d.ma120 != null ? convertPrice(d.ma120) : null,
    }));
  }, [chartData, convertPrice, isDomestic, currency]);

  // 현재가 / 등락률 (실시간 데이터 우선, 변환 적용)
  const lastData = convertedChartData.length > 0 ? convertedChartData[convertedChartData.length - 1] : null;
  const prevData = convertedChartData.length > 1 ? convertedChartData[convertedChartData.length - 2] : null;
  const currentPrice = realtimePrice ? convertPrice(realtimePrice.price) : (lastData?.close ?? 0);
  const prevClose = prevData?.close ?? 0;
  const changeAmount = prevClose ? currentPrice - prevClose : 0;
  const changePercent = prevClose !== 0
    ? ((changeAmount / prevClose) * 100)
    : 0;
  const isPositive = changeAmount >= 0;

  // ── 차트 데이터 매핑 헬퍼 ──
  const mapChartData = (json: { data: Record<string, unknown>[] }, minute = false): ChartData[] =>
    json.data.map((d: Record<string, unknown>) => {
      let time: string | number = d.Date as string;
      // 분봉: "YYYY-MM-DD HH:MM" → Unix timestamp (lightweight-charts 요구)
      if (minute && typeof time === 'string' && time.includes(' ')) {
        // 'Z' 붙여서 KST 시각 그대로 표시 (lightweight-charts는 UTC 기준)
        const ts = Math.floor(new Date(time.replace(' ', 'T') + ':00Z').getTime() / 1000);
        time = isNaN(ts) ? 0 : ts;
      }
      return {
        time,
        open: d.Open as number,
        high: d.High as number,
        low: d.Low as number,
        close: d.Close as number,
        volume: d.Volume as number,
        ma5: (d.MA_5 as number | null) ?? null,
        ma20: (d.MA_20 as number | null) ?? null,
        ma60: (d.MA_60 as number | null) ?? null,
        ma120: (d.MA_120 as number | null) ?? null,
      };
    });

  // ── 환율 로드 ──
  useEffect(() => {
    fetch(`${API_BASE}/api/exchange-rate`)
      .then(res => res.json())
      .then(data => {
        if (data.usd_krw) setExchangeRate(data.usd_krw);
      })
      .catch(err => console.error('환율 로딩 실패:', err));
  }, []);

  // ── 차트 데이터 로드 (기간별 차별화 + 백그라운드 로딩) ──
  const loadChart = useCallback((code: string, period = 'D') => {
    setLoading(true);

    const isMinute = ['1', '3', '5', '10', '15', '30', '60'].includes(period);
    setIsMinuteMode(isMinute);

    if (isMinute) {
      // 분봉: 단일 요청 (시그널 없음)
      fetch(`${API_BASE}/api/chart/${code}?minute=${period}`)
        .then(res => {
          if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
          return res.json();
        })
        .then(json => {
          setChartData(mapChartData(json, true));
          setSignals([]);
          setLoading(false);
        })
        .catch(err => {
          console.error('분봉 데이터 로딩 실패:', err);
          setLoading(false);
        });
      return;
    }

    // 일/주/월/년봉: 2단계 로딩
    const config = PERIOD_CONFIG[period] || PERIOD_CONFIG.D;

    // 1단계: 빠른 표시
    fetch(`${API_BASE}/api/chart/${code}?days=${config.initial}&period=${period}`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
        return res.json();
      })
      .then(json => {
        setChartData(mapChartData(json));
        if (json.signals) setSignals(json.signals.map((s: Record<string, unknown>) => ({
          time: s.date as string,
          type: s.type as 'buy' | 'sell',
          indicator: s.indicator as string,
          price: s.price as number,
          reason: s.reason as string,
        })));
        setLoading(false);

        // 2단계: 더 많은 과거 데이터 백그라운드 로딩
        if (config.full > config.initial) {
          fetch(`${API_BASE}/api/chart/${code}?days=${config.full}&period=${period}`)
            .then(res => res.ok ? res.json() : null)
            .then(fullJson => {
              if (fullJson) {
                setChartData(mapChartData(fullJson));
                if (fullJson.signals) setSignals(fullJson.signals.map((s: Record<string, unknown>) => ({
                  time: s.date as string,
                  type: s.type as 'buy' | 'sell',
                  indicator: s.indicator as string,
                  price: s.price as number,
                  reason: s.reason as string,
                })));
              }
            })
            .catch(() => { });
        }
      })
      .catch(err => {
        console.error('차트 데이터 로딩 실패:', err);
        setLoading(false);
      });
  }, []);

  // ── 즐겨찾기 로드 ──
  const loadFavorites = useCallback(() => {
    fetch(`${API_BASE}/api/favorites`)
      .then(res => res.json())
      .then((data: StockItem[]) => setFavorites(data))
      .catch(err => console.error('즐겨찾기 로딩 실패:', err));
  }, []);

  // ── 초기 로드 ──
  useEffect(() => {
    loadChart(stockCode);
    loadFavorites();
  }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  // ── 현재가 폴링 (5초 간격, 국내 종목만) ──
  useEffect(() => {
    if (!stockCode || !/^\d{6}$/.test(stockCode)) return;

    const fetchPrice = () => {
      fetch(`${API_BASE}/api/price/${stockCode}`)
        .then(res => {
          if (!res.ok) return null;
          return res.json();
        })
        .then(data => {
          if (data) {
            setRealtimePrice({
              price: data.price,
              open: data.open,
              high: data.high,
              low: data.low,
              acc_volume: data.acc_volume,
            });
          }
        })
        .catch(() => { });
    };

    fetchPrice();
    const interval = setInterval(fetchPrice, 5000);

    return () => clearInterval(interval);
  }, [stockCode]);

  // ── 종목 선택 ──
  const handleSelectStock = (code: string, name: string) => {
    setStockCode(code);
    setStockName(name);
    setRealtimePrice(null);
    setCurrency(/^\d{6}$/.test(code) ? 'KRW' : 'USD');
    setActiveTab('일');
    loadChart(code, 'D');
  };

  // ── 즐겨찾기 토글 ──
  const handleToggleFavorite = (code: string, name: string) => {
    const exists = favorites.some(f => f.code === code);
    if (exists) {
      fetch(`${API_BASE}/api/favorites/${code}`, { method: 'DELETE' })
        .then(res => res.json())
        .then(json => setFavorites(json.favorites))
        .catch(err => console.error('즐겨찾기 삭제 실패:', err));
    } else {
      fetch(`${API_BASE}/api/favorites`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, name }),
      })
        .then(res => res.json())
        .then(json => setFavorites(json.favorites))
        .catch(err => console.error('즐겨찾기 추가 실패:', err));
    }
  };

  // ── 즐겨찾기 삭제 ──
  const handleRemoveFavorite = (code: string) => {
    fetch(`${API_BASE}/api/favorites/${code}`, { method: 'DELETE' })
      .then(res => res.json())
      .then(json => setFavorites(json.favorites))
      .catch(err => console.error('즐겨찾기 삭제 실패:', err));
  };

  const tabs = ['10분', '30분', '60분', '|', '일', '주', '월', '년'];

  const TAB_TO_PERIOD: Record<string, string> = {
    '10분': '10', '30분': '30', '60분': '60',
    '일': 'D', '주': 'W', '월': 'M', '년': 'Y'
  };

  const handleTabClick = (tab: string) => {
    if (tab === '|') return;
    setActiveTab(tab);
    const period = TAB_TO_PERIOD[tab] || 'D';
    loadChart(stockCode, period);
  };

  return (
    <div className="app-container">
      {/* 헤더 */}
      <header className="header">
        <div className="header-left">
          <h1 className="stock-name">{stockName}</h1>
          <span className="stock-code">{stockCode}</span>
        </div>
        <div className="header-center">
          <span className={`current-price ${isPositive ? 'price-up' : 'price-down'}`}>
            {currency === 'KRW'
              ? `${Math.round(currentPrice).toLocaleString()}원`
              : `$${currentPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}
          </span>
          <span className={`change-info ${isPositive ? 'price-up' : 'price-down'}`}>
            {isPositive ? '+' : ''}{currency === 'KRW'
              ? Math.round(changeAmount).toLocaleString()
              : changeAmount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            ({isPositive ? '+' : ''}{changePercent.toFixed(2)}%)
          </span>
          <div
            className={`currency-switch ${currency === 'USD' ? 'usd' : 'krw'}`}
            onClick={() => setCurrency(c => c === 'KRW' ? 'USD' : 'KRW')}
            title="통화 전환"
          >
            <span className="switch-label">₩</span>
            <span className="switch-label">$</span>
            <div className="switch-slider" />
          </div>
        </div>
        <div className="header-right">
          <SearchBar
            onSelect={handleSelectStock}
            onToggleFavorite={handleToggleFavorite}
            favorites={favorites}
          />
        </div>
      </header>

      {/* 즐겨찾기 */}
      <Favorites
        items={favorites}
        onSelect={handleSelectStock}
        onRemove={handleRemoveFavorite}
        activeCode={stockCode}
      />

      {/* MA 범례 + 분석 토글 */}
      <div className="chart-legend-bar">
        {!isMinuteMode && (
          <div className="ma-legend">
            <span className="ma-item ma-5">MA5</span>
            <span className="ma-item ma-20">MA20</span>
            <span className="ma-item ma-60">MA60</span>
            <span className="ma-item ma-120">MA120</span>
          </div>
        )}
        {!isMinuteMode && (
          <div className="signal-toggles">
            {(['RSI', 'BB', 'MACD', 'STOCH', 'EMA'] as const).map(ind => (
              <button
                key={ind}
                className={`signal-btn ${activeIndicators.includes(ind) ? 'active' : ''}`}
                data-indicator={ind}
                onClick={() => setActiveIndicators(prev =>
                  prev.includes(ind) ? prev.filter(x => x !== ind) : [...prev, ind]
                )}
              >
                {ind}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 차트 */}
      <main className="chart-container">
        {loading && <div className="loading-overlay">로딩 중...</div>}
        <StockChart
          data={convertedChartData}
          realtimePrice={realtimePrice}
          isMinute={isMinuteMode}
          signals={signals}
          activeIndicators={activeIndicators}
        />
      </main>

      {/* 분봉 안내 메시지 */}
      {isMinuteMode && (
        <p className="minute-notice">※ 분봉 데이터는 당일 장중 데이터만 제공됩니다.</p>
      )}

      {/* 기간 탭 */}
      <nav className="period-tabs">
        {tabs.map((tab, idx) => (
          tab === '|' ? (
            <span key={`sep-${idx}`} className="tab-separator">|</span>
          ) : (
            <button
              key={tab}
              className={`tab-btn ${activeTab === tab ? 'active' : ''}`}
              onClick={() => handleTabClick(tab)}
            >
              {tab}
            </button>
          )
        ))}
      </nav>
    </div>
  );
}

export default App;