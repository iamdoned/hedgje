import { useEffect, useRef } from 'react';
import {
    createChart,
    ColorType,
    CandlestickSeries,
    LineSeries,
    HistogramSeries,
    createSeriesMarkers,
} from 'lightweight-charts';
import type {
    IChartApi,
    Time,
    ISeriesApi,
    SeriesMarker,
} from 'lightweight-charts';

// [데이터 타입 정의]
export interface ChartData {
    time: string | number;   // 일봉: "YYYY-MM-DD", 분봉: Unix timestamp
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
    ma5?: number | null;
    ma20?: number | null;
    ma60?: number | null;
    ma120?: number | null;
}

export interface RealtimePrice {
    price: number;
    open: number;
    high: number;
    low: number;
    acc_volume: number;
}

export interface Signal {
    time: string | number;  // 변환된 시간
    type: 'buy' | 'sell';
    indicator: string;      // "RSI" | "BB" | "MACD" | "STOCH" | "EMA"
    price: number;
    reason: string;
}

interface StockChartProps {
    data: ChartData[];
    realtimePrice?: RealtimePrice | null;
    isMinute?: boolean;
    signals?: Signal[];
    activeIndicators?: string[];
}

const StockChart: React.FC<StockChartProps> = ({
    data,
    realtimePrice,
    isMinute = false,
    signals = [],
    activeIndicators = [],
}) => {
    const chartContainerRef = useRef<HTMLDivElement>(null);
    const chartRef = useRef<IChartApi | null>(null);
    const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
    const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);
    const tooltipRef = useRef<HTMLDivElement | null>(null);

    useEffect(() => {
        if (!chartContainerRef.current) return;

        const container = chartContainerRef.current;

        // 툴팁 엘리먼트 생성
        let tooltip = tooltipRef.current;
        if (!tooltip) {
            tooltip = document.createElement('div');
            tooltip.className = 'signal-tooltip';
            tooltip.style.display = 'none';
            container.appendChild(tooltip);
            tooltipRef.current = tooltip;
        }

        const chart = createChart(container, {
            layout: {
                background: { type: ColorType.Solid, color: '#0D0D0D' },
                textColor: '#999',
                fontFamily: "'Inter', sans-serif",
            },
            grid: {
                vertLines: { color: 'rgba(255,255,255,0.04)' },
                horzLines: { color: 'rgba(255,255,255,0.04)' },
            },
            width: container.clientWidth,
            height: container.clientHeight,
            crosshair: {
                vertLine: { color: 'rgba(255,255,255,0.2)', width: 1, style: 2 },
                horzLine: { color: 'rgba(255,255,255,0.2)', width: 1, style: 2 },
            },
            rightPriceScale: {
                borderColor: 'rgba(255,255,255,0.1)',
                scaleMargins: { top: 0.05, bottom: 0.25 },
            },
            timeScale: {
                borderColor: 'rgba(255,255,255,0.1)',
                timeVisible: isMinute,
                secondsVisible: false,
            },
        });

        chartRef.current = chart;

        // 1. 캔들스틱 시리즈
        const candleSeries = chart.addSeries(CandlestickSeries, {
            upColor: '#ef5350',
            downColor: '#1976d2',
            borderVisible: false,
            wickUpColor: '#ef5350',
            wickDownColor: '#1976d2',
        });
        candleRef.current = candleSeries;

        // 2. 이동평균선 시리즈
        const maConfigs = [
            { key: 'ma5' as const, color: '#ff6b6b', width: 1 },
            { key: 'ma20' as const, color: '#51cf66', width: 1 },
            { key: 'ma60' as const, color: '#cc5de8', width: 1 },
            { key: 'ma120' as const, color: '#fcc419', width: 1 },
        ] as const;

        const maSeries = maConfigs.map(({ color, width }) =>
            chart.addSeries(LineSeries, {
                color,
                lineWidth: width as 1,
                crosshairMarkerVisible: false,
                priceLineVisible: false,
                lastValueVisible: false,
            })
        );

        // 3. 거래량 히스토그램
        const volumeSeries = chart.addSeries(HistogramSeries, {
            priceFormat: { type: 'volume' },
            priceScaleId: 'volume',
        });
        volumeRef.current = volumeSeries;
        chart.priceScale('volume').applyOptions({
            scaleMargins: { top: 0.82, bottom: 0 },
            borderVisible: false,
        });

        // 4. 데이터 주입
        if (data && data.length > 0) {
            candleSeries.setData(data.map(d => ({
                time: d.time as Time,
                open: d.open,
                high: d.high,
                low: d.low,
                close: d.close,
            })));

            maConfigs.forEach(({ key }, i) => {
                const maData = data
                    .filter(d => d[key] != null)
                    .map(d => ({ time: d.time as Time, value: d[key] as number }));
                if (maData.length > 0) maSeries[i].setData(maData);
            });

            volumeSeries.setData(data.map(d => ({
                time: d.time as Time,
                value: d.volume ?? 0,
                color: d.close >= d.open
                    ? 'rgba(239,83,80,0.5)'
                    : 'rgba(25,118,210,0.5)',
            })));

            // ── 5. Buy/Sell 마커 설정 ──
            if (activeIndicators.length > 0 && signals.length > 0) {
                const filteredSignals = signals.filter(s =>
                    activeIndicators.includes(s.indicator)
                );

                // 시간+타입별 그룹화 → 중복 카운트
                const groupKey = (s: Signal) => `${s.time}|${s.type}`;
                const grouped = new Map<string, Signal[]>();
                for (const s of filteredSignals) {
                    const key = groupKey(s);
                    if (!grouped.has(key)) grouped.set(key, []);
                    grouped.get(key)!.push(s);
                }

                const markers: SeriesMarker<Time>[] = [];
                for (const [, group] of grouped) {
                    const first = group[0];
                    const count = group.length;
                    const isBuy = first.type === 'buy';
                    const text = count > 1 ? `${isBuy ? 'BUY' : 'SELL'} ×${count}` : (isBuy ? 'BUY' : 'SELL');

                    markers.push({
                        time: first.time as Time,
                        position: isBuy ? 'belowBar' : 'aboveBar',
                        color: isBuy ? '#26a69a' : '#ef5350',
                        shape: isBuy ? 'arrowUp' : 'arrowDown',
                        text,
                        size: count > 1 ? 2 : 1,
                    });
                }

                // 시간순 정렬 필수
                markers.sort((a, b) => {
                    const ta = typeof a.time === 'string' ? a.time : String(a.time);
                    const tb = typeof b.time === 'string' ? b.time : String(b.time);
                    return ta < tb ? -1 : ta > tb ? 1 : 0;
                });

                createSeriesMarkers(candleSeries, markers);
            }

            // 기본 표시 범위
            const visibleBars = Math.min(isMinute ? data.length : 190, data.length);
            chart.timeScale().setVisibleLogicalRange({
                from: data.length - visibleBars,
                to: data.length - 1,
            });
        }

        // ── 6. 크로스헤어 이동 시 시그널 툴팁 ──
        if (activeIndicators.length > 0 && signals.length > 0 && tooltip) {
            const filteredSignals = signals.filter(s =>
                activeIndicators.includes(s.indicator)
            );

            chart.subscribeCrosshairMove((param) => {
                if (!param.time || !tooltip) {
                    tooltip!.style.display = 'none';
                    return;
                }

                const timeStr = typeof param.time === 'object'
                    ? `${param.time.year}-${String(param.time.month).padStart(2, '0')}-${String(param.time.day).padStart(2, '0')}`
                    : String(param.time);

                const matching = filteredSignals.filter(s => {
                    const st = typeof s.time === 'string' ? s.time : String(s.time);
                    return st === timeStr;
                });

                if (matching.length === 0) {
                    tooltip!.style.display = 'none';
                    return;
                }

                const lines = matching.map(s => {
                    const icon = s.type === 'buy' ? '▲' : '▼';
                    const color = s.type === 'buy' ? '#26a69a' : '#ef5350';
                    return `<span style="color:${color}">${icon} ${s.indicator}</span> ${s.reason}`;
                });

                tooltip!.innerHTML = lines.join('<br/>');
                tooltip!.style.display = 'block';

                // 위치 계산
                const point = param.point;
                if (point) {
                    const left = point.x + 16;
                    const top = point.y - 10;
                    tooltip!.style.left = `${left}px`;
                    tooltip!.style.top = `${top}px`;
                }
            });
        }

        // 7. 리사이즈
        const ro = new ResizeObserver(entries => {
            for (const entry of entries) {
                const { width, height } = entry.contentRect;
                chart.applyOptions({ width, height });
            }
        });
        ro.observe(container);

        return () => {
            ro.disconnect();
            chart.remove();
            // 툴팁은 유지 (container 안에 있으므로 chart.remove와 무관)
        };
    }, [data, isMinute, signals, activeIndicators]);

    // 실시간 가격 업데이트 (캔들 + 거래량) — 일봉 전용
    useEffect(() => {
        if (!realtimePrice || !candleRef.current || !data.length || isMinute) return;

        const today = new Date().toISOString().split('T')[0];
        const lastDate = data[data.length - 1].time;

        if (lastDate !== today) return;

        candleRef.current.update({
            time: today as Time,
            open: realtimePrice.open,
            high: realtimePrice.high,
            low: realtimePrice.low,
            close: realtimePrice.price,
        });

        if (volumeRef.current) {
            volumeRef.current.update({
                time: today as Time,
                value: realtimePrice.acc_volume,
                color: realtimePrice.price >= realtimePrice.open
                    ? 'rgba(239,83,80,0.5)'
                    : 'rgba(25,118,210,0.5)',
            });
        }
    }, [realtimePrice]);

    return (
        <div
            ref={chartContainerRef}
            style={{ position: 'relative', width: '100%', height: '100%' }}
        />
    );
};

export default StockChart;