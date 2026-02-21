import { useEffect, useRef } from 'react';
import {
    createChart,
    ColorType,
    CandlestickSeries,
    LineSeries,
    HistogramSeries,
} from 'lightweight-charts';
import type {
    IChartApi,
    Time,
    ISeriesApi,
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

interface StockChartProps {
    data: ChartData[];
    realtimePrice?: RealtimePrice | null;
    isMinute?: boolean;
}

const StockChart: React.FC<StockChartProps> = ({ data, realtimePrice, isMinute = false }) => {
    const chartContainerRef = useRef<HTMLDivElement>(null);
    const chartRef = useRef<IChartApi | null>(null);
    const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
    const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);

    useEffect(() => {
        if (!chartContainerRef.current) return;

        const container = chartContainerRef.current;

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

        // 4. 데이터 주입 (time은 App.tsx에서 이미 변환 완료)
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

            // 기본 표시 범위
            const visibleBars = Math.min(isMinute ? data.length : 190, data.length);
            chart.timeScale().setVisibleLogicalRange({
                from: data.length - visibleBars,
                to: data.length - 1,
            });
        }

        // 5. 리사이즈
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
        };
    }, [data, isMinute]);

    // 실시간 가격 업데이트 (캔들 + 거래량) — 일봉 전용
    useEffect(() => {
        if (!realtimePrice || !candleRef.current || !data.length || isMinute) return;

        const today = new Date().toISOString().split('T')[0];
        const lastDate = data[data.length - 1].time;

        // 마지막 캔들이 오늘이 아니면 (휴장) 새 캔들 생성 방지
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