import { useState, useEffect, useCallback } from 'react';
import './App.css';
import StockChart from './components/StockChart';
import SearchBar from './components/SearchBar';
import Favorites from './components/Favorites';
import type { ChartData } from './components/StockChart';
import type { RealtimePrice } from './components/StockChart';

interface StockItem {
  code: string;
  name: string;
}

const API_BASE = 'http://localhost:8000';

function App() {
  const [chartData, setChartData] = useState<ChartData[]>([]);
  const [stockCode, setStockCode] = useState('005930');
  const [stockName, setStockName] = useState('삼성전자');
  const [favorites, setFavorites] = useState<StockItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<string>('일');
  const [realtimePrice, setRealtimePrice] = useState<RealtimePrice | null>(null);
  const [currency, setCurrency] = useState<'KRW' | 'USD'>('KRW');

  const isDomestic = /^\d{6}$/.test(stockCode);
  const formatPrice = (p: number) =>
    currency === 'KRW'
      ? `${p.toLocaleString()}원`
      : `$${p.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  // 현재가 / 등락률 (실시간 데이터 우선)
  const lastData = chartData.length > 0 ? chartData[chartData.length - 1] : null;
  const prevData = chartData.length > 1 ? chartData[chartData.length - 2] : null;
  const currentPrice = realtimePrice?.price ?? lastData?.close ?? 0;
  const prevClose = prevData?.close ?? 0;
  const changeAmount = prevClose ? currentPrice - prevClose : 0;
  const changePercent = prevClose !== 0
    ? ((changeAmount / prevClose) * 100)
    : 0;
  const isPositive = changeAmount >= 0;

  // ── 차트 데이터 매핑 헬퍼 ──
  const mapChartData = (json: { data: Record<string, unknown>[] }): ChartData[] =>
    json.data.map((d: Record<string, unknown>) => ({
      time: d.Date as string,
      open: d.Open as number,
      high: d.High as number,
      low: d.Low as number,
      close: d.Close as number,
      volume: d.Volume as number,
      ma5: d.MA_5 as number | null,
      ma20: d.MA_20 as number | null,
      ma60: d.MA_60 as number | null,
      ma120: d.MA_120 as number | null,
    }));

  // ── 차트 데이터 로드 (점진적: 1년→5년) ──
  const loadChart = useCallback((code: string, period = 'D') => {
    setLoading(true);

    const isMinute = ['1', '3', '5', '10', '15', '30', '60'].includes(period);
    const baseUrl = isMinute
      ? `${API_BASE}/api/chart/${code}?minute=${period}`
      : `${API_BASE}/api/chart/${code}?days=365&period=${period}`;

    // 1단계: 빠른 표시
    fetch(baseUrl)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
        return res.json();
      })
      .then((json) => {
        setChartData(mapChartData(json));
        setLoading(false);

        // 2단계: 일봉일 때만 5년치 백그라운드
        if (period === 'D' && !isMinute) {
          fetch(`${API_BASE}/api/chart/${code}?days=1825&period=D`)
            .then((res) => res.ok ? res.json() : null)
            .then((fullJson) => {
              if (fullJson) setChartData(mapChartData(fullJson));
            })
            .catch(() => { });
        }
      })
      .catch((err) => {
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

  const tabs = isDomestic
    ? ['1분', '3분', '5분', '10분', '15분', '30분', '60분', '|', '일', '주', '월', '년']
    : ['일', '주', '월', '년'];

  const TAB_TO_PERIOD: Record<string, string> = {
    '1분': '1', '3분': '3', '5분': '5', '10분': '10', '15분': '15', '30분': '30', '60분': '60',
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
            {formatPrice(currentPrice)}
          </span>
          <span className={`change-info ${isPositive ? 'price-up' : 'price-down'}`}>
            {isPositive ? '+' : ''}{currency === 'KRW' ? changeAmount.toLocaleString() : changeAmount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            ({isPositive ? '+' : ''}{changePercent.toFixed(2)}%)
          </span>
          <button
            className="currency-toggle"
            onClick={() => setCurrency(c => c === 'KRW' ? 'USD' : 'KRW')}
            title="통화 전환"
          >
            {currency === 'KRW' ? '₩' : '$'}
          </button>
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

      {/* MA 범례 */}
      <div className="ma-legend">
        <span className="ma-item ma-5">MA5</span>
        <span className="ma-item ma-20">MA20</span>
        <span className="ma-item ma-60">MA60</span>
        <span className="ma-item ma-120">MA120</span>
      </div>

      {/* 차트 */}
      <main className="chart-container">
        {loading && <div className="loading-overlay">로딩 중...</div>}
        <StockChart data={chartData} realtimePrice={realtimePrice} />
      </main>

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