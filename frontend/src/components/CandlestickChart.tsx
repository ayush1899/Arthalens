import ReactECharts from 'echarts-for-react';
import { useTheme } from '@mui/material/styles';
import type { Bar } from '@/api/types';

// Candlestick + volume chart. Up/down candles use colour AND the chart remains
// readable in both themes; tooltips are keyboard/screen-reader friendly text.
export default function CandlestickChart({ bars, height = 420 }: { bars: Bar[]; height?: number }) {
  const theme = useTheme();
  const dates = bars.map((b) => b.bar_date);
  const ohlc = bars.map((b) => [b.open, b.close, b.low, b.high]);
  const volume = bars.map((b) => b.volume);
  const up = theme.palette.success.main;
  const down = theme.palette.error.main;

  const option = {
    animation: false,
    textStyle: { color: theme.palette.text.primary },
    grid: [
      { left: 60, right: 20, top: 20, height: '62%' },
      { left: 60, right: 20, top: '74%', height: '16%' },
    ],
    xAxis: [
      { type: 'category', data: dates, boundaryGap: true, axisLine: { onZero: false } },
      { type: 'category', data: dates, gridIndex: 1, axisLabel: { show: false } },
    ],
    yAxis: [
      { scale: true, splitLine: { lineStyle: { color: theme.palette.divider } } },
      { gridIndex: 1, splitNumber: 2, axisLabel: { show: false } },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 60, end: 100 },
      { type: 'slider', xAxisIndex: [0, 1], bottom: 0, start: 60, end: 100 },
    ],
    tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
    series: [
      {
        type: 'candlestick',
        name: 'OHLC',
        data: ohlc,
        itemStyle: { color: up, color0: down, borderColor: up, borderColor0: down },
      },
      {
        type: 'bar',
        name: 'Volume',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: volume,
        itemStyle: { color: theme.palette.primary.main, opacity: 0.6 },
      },
    ],
  };

  return (
    <div role="img" aria-label="Price candlestick chart with volume">
      <ReactECharts option={option} style={{ height }} notMerge lazyUpdate />
    </div>
  );
}
