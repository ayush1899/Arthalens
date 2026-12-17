import { Link as RouterLink, useParams } from 'react-router-dom';
import {
  Box, Button, Card, CardContent, Chip, Grid, Skeleton, Table, TableBody, TableCell,
  TableRow, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import ChangeValue from '@/components/ChangeValue';
import ProvenanceChip from '@/components/ProvenanceChip';
import StaleWarning from '@/components/StaleWarning';
import CandlestickChart from '@/components/CandlestickChart';
import { useStockDetail, useStockFilings, useStockHistory } from '@/api/queries';
import { formatINR, formatIST, humanizeINR } from '@/lib/format';

const BASIS_COLOR: Record<string, 'default' | 'success' | 'info' | 'warning'> = {
  reported: 'success',
  calculated: 'info',
  estimated: 'warning',
  adjusted: 'info',
  unavailable: 'default',
};

export default function StockDetail() {
  const { symbol = '' } = useParams();
  const detail = useStockDetail(symbol);
  const history = useStockHistory(symbol);
  const filings = useStockFilings(symbol);

  if (detail.isLoading) return <Skeleton height={400} />;
  if (detail.isError || !detail.data) return <Typography>Stock not found.</Typography>;

  const d = detail.data;
  const q = d.quote;
  const f = d.fundamentals as Record<string, { value: number | null; basis: string; unit: string }>;

  return (
    <Box>
      <PageHeader
        title={`${d.symbol} · ${d.name}`}
        subtitle={`${d.sector} · ${d.industry} · ${d.exchange}`}
        action={
          <Button component={RouterLink} to="/forecast" variant="outlined">
            Forecast Lab
          </Button>
        }
      />

      <StaleWarning provenance={q.provenance} />

      <Grid container spacing={2}>
        <Grid item xs={12} md={4}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="overline" color="text.secondary">Last price</Typography>
              <Typography variant="h2">{formatINR(q.last_price)}</Typography>
              <ChangeValue change={q.change} changePct={q.change_pct} />
              <Box mt={1}><ProvenanceChip provenance={q.provenance} /></Box>
              <Table size="small" sx={{ mt: 1 }}>
                <TableBody>
                  <TableRow><TableCell>Open</TableCell><TableCell align="right">{formatINR(q.open)}</TableCell></TableRow>
                  <TableRow><TableCell>High</TableCell><TableCell align="right">{formatINR(q.high)}</TableCell></TableRow>
                  <TableRow><TableCell>Low</TableCell><TableCell align="right">{formatINR(q.low)}</TableCell></TableRow>
                  <TableRow><TableCell>Prev close</TableCell><TableCell align="right">{formatINR(q.prev_close)}</TableCell></TableRow>
                  <TableRow><TableCell>52w high</TableCell><TableCell align="right">{formatINR(q.week52_high)}</TableCell></TableRow>
                  <TableRow><TableCell>52w low</TableCell><TableCell align="right">{formatINR(q.week52_low)}</TableCell></TableRow>
                  <TableRow><TableCell>Market time</TableCell><TableCell align="right">{formatIST(q.market_ts)}</TableCell></TableRow>
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={8}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Price history (corporate-action adjusted)</Typography>
              {history.isLoading ? (
                <Skeleton height={420} />
              ) : (
                <CandlestickChart bars={history.data?.bars ?? []} />
              )}
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Fundamentals</Typography>
              <Typography variant="caption" color="text.secondary">
                Each value is labelled by basis — never presented as reported unless it is.
              </Typography>
              <Table size="small" sx={{ mt: 1 }}>
                <TableBody>
                  {Object.entries(f).map(([key, m]) => (
                    <TableRow key={key}>
                      <TableCell>{key.replace(/_/g, ' ')}</TableCell>
                      <TableCell align="right">
                        {m.value == null
                          ? '—'
                          : m.unit === 'INR'
                            ? humanizeINR(m.value)
                            : `${m.value}${m.unit === '%' ? '%' : m.unit === 'x' ? '×' : ''}`}
                      </TableCell>
                      <TableCell align="right">
                        <Chip size="small" label={m.basis} color={BASIS_COLOR[m.basis] ?? 'default'} variant="outlined" />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined" sx={{ mb: 2 }}>
            <CardContent>
              <Typography variant="h3" gutterBottom>Risk metrics</Typography>
              {d.risk_metrics?.annualized_volatility ? (
                <Table size="small">
                  <TableBody>
                    <TableRow><TableCell>Annualised volatility</TableCell><TableCell align="right">{(d.risk_metrics.annualized_volatility.value * 100).toFixed(2)}%</TableCell></TableRow>
                    <TableRow><TableCell>Max drawdown</TableCell><TableCell align="right">{(d.risk_metrics.max_drawdown.value * 100).toFixed(2)}%</TableCell></TableRow>
                  </TableBody>
                </Table>
              ) : <Typography color="text.secondary">Insufficient data.</Typography>}
            </CardContent>
          </Card>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Peers</Typography>
              <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
                {d.peers?.map((p: { symbol: string }) => (
                  <Chip key={p.symbol} label={p.symbol} component={RouterLink} to={`/stocks/${p.symbol}`} clickable />
                ))}
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Exchange filings</Typography>
              {filings.data?.map((fl: { external_id: string; title: string; filing_type: string; filed_at: string; provenance: any }) => (
                <Box key={fl.external_id} sx={{ py: 1, borderBottom: '1px solid', borderColor: 'divider' }}>
                  <Typography variant="body2" fontWeight={600}>{fl.title}</Typography>
                  <Typography variant="caption" color="text.secondary">
                    {fl.filing_type} · {formatIST(fl.filed_at)}
                  </Typography>{' '}
                  <ProvenanceChip provenance={fl.provenance} />
                </Box>
              ))}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
