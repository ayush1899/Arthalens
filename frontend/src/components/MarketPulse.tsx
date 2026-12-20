import { useState } from 'react';
import { Box, Card, CardContent, Chip, MenuItem, Select, Skeleton, Stack, ToggleButton, ToggleButtonGroup, Typography, useTheme } from '@mui/material';
import ReactECharts from 'echarts-for-react';
import { useStockHistory } from '@/api/queries';
import type { Bar, IndexDTO } from '@/api/types';
import { formatINR, formatPct } from '@/lib/format';
import ProvenanceChip from './ProvenanceChip';

export function PriceLens({ symbols }: { symbols: string[] }) {
  const [selected, select] = useState('');
  const [range, setRange] = useState(63);
  const symbol = symbols.includes(selected) ? selected : symbols[0] ?? '';
  const history = useStockHistory(symbol);
  const bars: Bar[] = (history.data?.bars ?? []).slice(-range);
  const close = bars.map(b => b.close);
  const last = close[close.length - 1];
  const change = close[0] ? (last / close[0] - 1) * 100 : undefined;
  const { palette } = useTheme();
  const accent = (change ?? 0) >= 0 ? palette.success.main : palette.error.main;
  const dates = bars.map(b => b.bar_date);
  const axis = { type: 'category', data: dates, boundaryGap: false, axisTick: { show: false }, axisLine: { show: false } };
  const option = {
    animation: false,
    tooltip: { trigger: 'axis', confine: true, renderMode: 'richText' },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    grid: [{ left: 24, right: 24, top: 25, bottom: 78, containLabel: true }, { left: 24, right: 24, height: 40, bottom: 26 }],
    xAxis: [{ ...axis, axisLabel: { show: false } }, { ...axis, gridIndex: 1, axisLabel: { color: palette.text.secondary, hideOverlap: true, formatter: (v: string) => v.slice(5) } }],
    yAxis: [{ scale: true, splitNumber: 4, splitLine: { lineStyle: { color: palette.divider, type: 'dashed' } },
      axisLabel: { color: palette.text.secondary, inside: true, verticalAlign: 'bottom', padding: 3 } },
      { gridIndex: 1, show: false }],
    series: [
      { name: 'Close (INR)', type: 'line', data: close, showSymbol: false, lineStyle: { width: 2.5 }, color: accent,
        areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [{ offset: 0, color: accent + '60' }, { offset: 1, color: accent + '02' }] } } },
      { name: 'Volume', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: bars.map(b => b.volume),
        itemStyle: { color: palette.secondary.main, opacity: 0.45, borderRadius: [2, 2, 0, 0] } },
    ],
  };
  return <Card><CardContent>
    <Stack direction="row" flexWrap="wrap" gap={1} justifyContent="space-between" alignItems="center">
      <Typography variant="h3">Price & volume</Typography>
      {symbol && <Select size="small" inputProps={{ 'aria-label': 'Chart stock' }} value={symbol}
        onChange={e => select(e.target.value)}>{symbols.map(s => <MenuItem key={s} value={s}>{s}</MenuItem>)}</Select>}
    </Stack>
    {history.isLoading ? <Skeleton height={310} /> : !bars.length ?
      <Typography sx={{ py: 5 }} color="text.secondary">No price history available.</Typography> : <>
      <Stack direction="row" flexWrap="wrap" alignItems="center" justifyContent="space-between" gap={1} my={1.5}>
        <Stack direction="row" alignItems="baseline" gap={1}>
          <Typography variant="h2">{formatINR(last)}</Typography>
          <Typography fontWeight={700} color={accent}>{formatPct(change)}</Typography>
        </Stack>
        <ToggleButtonGroup size="small" exclusive value={range} aria-label="Trading sessions"
          onChange={(_, value) => { if (value) setRange(value); }}>
          {[21, 63, 126, 252].map(n => <ToggleButton key={n} value={n}>{n}D</ToggleButton>)}
        </ToggleButtonGroup>
      </Stack>
      <Box role="img" aria-label={symbol + ' closing prices and volume over ' + bars.length + ' sessions, change ' + formatPct(change)}>
        <ReactECharts option={option} notMerge style={{ height: 258, width: '100%' }} />
      </Box>
      <Stack direction="row" flexWrap="wrap" alignItems="center" justifyContent="space-between" gap={1}>
        <Typography variant="caption" color="text.secondary">{dates[0]} – {dates[dates.length - 1]} · {bars.length} sessions</Typography>
        <ProvenanceChip provenance={history.data?.provenance} />
      </Stack>
    </>}
  </CardContent></Card>;
}

export function Breadth({ indices }: { indices: IndexDTO[] }) {
  const [code, setCode] = useState('');
  const available = indices.filter(i => i.advances != null && i.declines != null);
  const index = available.find(i => i.code === code) ?? available[0];
  const up = index?.advances ?? 0;
  const down = index?.declines ?? 0;
  const total = up + down;
  const pct = total ? up / total * 100 : 0;
  return <Card sx={{ height: '100%' }}><CardContent>
    <Typography variant="h3" mb={1.5}>Market breadth</Typography>
    {index ? <Select size="small" fullWidth inputProps={{ 'aria-label': 'Breadth index' }} value={index.code}
      onChange={e => setCode(e.target.value)}>{available.map(i => <MenuItem key={i.code} value={i.code}>{i.name}</MenuItem>)}</Select> : null}
    {total ? <>
      <Box sx={{ width: 174, height: 174, mx: 'auto', my: 3, borderRadius: '50%', display: 'grid', placeItems: 'center',
        background: t => 'conic-gradient(' + t.palette.success.main + ' ' + pct + '%, ' + t.palette.error.main + ' 0)' }}>
        <Stack alignItems="center" justifyContent="center" sx={{ bgcolor: 'background.paper', width: 144, height: 144, borderRadius: '50%' }}>
          <Typography variant="h2" sx={{ fontSize: 32 }}>{pct.toFixed(1)}%</Typography>
          <Typography variant="caption" color="text.secondary">Advancing</Typography>
        </Stack>
      </Box>
      <Stack direction="row" flexWrap="wrap" gap={1} justifyContent="center">
        <Chip color="success" variant="outlined" label={'↑ ' + up + ' up'} />
        <Chip color="error" variant="outlined" label={'↓ ' + down + ' down'} />
      </Stack>
      <Typography variant="caption" color="text.secondary" display="block" textAlign="center" mt={2}>Excludes unchanged stocks</Typography>
    </> : <Typography color="text.secondary" my={3}>No advance and decline counts available.</Typography>}
  </CardContent></Card>;
}
