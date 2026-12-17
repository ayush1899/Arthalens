import ReactECharts from 'echarts-for-react';
import { useTheme } from '@mui/material/styles';

interface Cell {
  sector: string;
  symbol: string;
  name: string;
  change_pct: number;
}

export default function SectorHeatmap({ cells }: { cells: Cell[] }) {
  const theme = useTheme();
  const data = cells.map((c) => ({
    name: c.symbol,
    value: Math.max(1, 1),
    changePct: c.change_pct,
    sector: c.sector,
  }));

  const option = {
    tooltip: {
      formatter: (p: { data: { name: string; sector: string; changePct: number } }) =>
        `${p.data.name} (${p.data.sector})<br/>${p.data.changePct > 0 ? '+' : ''}${p.data.changePct}%`,
    },
    visualMap: {
      min: -3,
      max: 3,
      dimension: 'changePct',
      inRange: { color: [theme.palette.error.main, '#9e9e9e', theme.palette.success.main] },
      show: true,
      left: 'right',
      top: 'center',
      text: ['+% ', '-%'],
      textStyle: { color: theme.palette.text.primary },
    },
    series: [
      {
        type: 'treemap',
        roam: false,
        breadcrumb: { show: false },
        label: { show: true, formatter: '{b}', color: '#fff' },
        levels: [{ itemStyle: { gapWidth: 2, borderColor: theme.palette.background.default } }],
        data: data.map((d) => ({ ...d, value: 1 })),
        visualDimension: 'changePct',
      },
    ],
  };

  return (
    <div role="img" aria-label="Sector performance heat map">
      <ReactECharts option={option} style={{ height: 360 }} notMerge />
    </div>
  );
}
