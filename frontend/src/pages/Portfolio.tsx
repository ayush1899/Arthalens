import { useState } from 'react';
import {
  Alert, Box, Button, Card, CardContent, Grid, MenuItem, Select, Stack, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import PageHeader from '@/components/PageHeader';
import ChangeValue from '@/components/ChangeValue';
import { usePortfolio, usePortfolios } from '@/api/queries';
import { api } from '@/api/client';
import { formatINR, humanizeINR } from '@/lib/format';

export default function Portfolio() {
  const qc = useQueryClient();
  const portfolios = usePortfolios();
  const [selected, setSelected] = useState<string>('');
  const [newName, setNewName] = useState('');
  const activeId = selected || portfolios.data?.[0]?.id || '';
  const detail = usePortfolio(activeId);

  const [txn, setTxn] = useState({ symbol: 'RELIANCE', txn_type: 'buy', quantity: 10, price: 1200, trade_date: new Date().toISOString().slice(0, 10) });

  const createPortfolio = async () => {
    if (!newName) return;
    await api.post('/portfolios', { name: newName });
    setNewName('');
    qc.invalidateQueries({ queryKey: ['portfolios'] });
  };

  const addTxn = async () => {
    await api.post(`/portfolios/${activeId}/transactions`, txn);
    qc.invalidateQueries({ queryKey: ['portfolio', activeId] });
  };

  const importCsv = async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    await api.post(`/portfolios/${activeId}/import`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
    qc.invalidateQueries({ queryKey: ['portfolio', activeId] });
  };

  const d = detail.data;

  return (
    <Box>
      <PageHeader title="Portfolio" subtitle="Holdings, P&L, XIRR and risk analytics (per user, private)." />

      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2 }}>
        <Select
          size="small" value={activeId} displayEmpty sx={{ minWidth: 220 }}
          onChange={(e) => setSelected(e.target.value)}
        >
          {portfolios.data?.length === 0 && <MenuItem value="">No portfolios yet</MenuItem>}
          {portfolios.data?.map((p: { id: string; name: string }) => (
            <MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>
          ))}
        </Select>
        <TextField size="small" label="New portfolio name" value={newName} onChange={(e) => setNewName(e.target.value)} />
        <Button variant="contained" onClick={createPortfolio}>Create</Button>
      </Stack>

      {!activeId && <Alert severity="info">Create a portfolio to begin.</Alert>}

      {d && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={8}>
            <Card variant="outlined" sx={{ mb: 2 }}>
              <CardContent>
                <Typography variant="h3" gutterBottom>Summary</Typography>
                <Grid container spacing={2}>
                  <Metric label="Market value" value={humanizeINR(d.summary.market_value)} />
                  <Metric label="Invested" value={humanizeINR(d.summary.invested)} />
                  <Metric label="Unrealised P&L" node={<ChangeValue change={d.summary.unrealized_pnl} />} />
                  <Metric label="Realised P&L" node={<ChangeValue change={d.summary.realized_pnl} />} />
                  <Metric label="XIRR" value={d.summary.xirr_pct != null ? `${d.summary.xirr_pct}%` : '—'} />
                  <Metric label="Concentration" value={`${d.summary.concentration_pct}%`} />
                </Grid>
              </CardContent>
            </Card>

            <Card variant="outlined">
              <CardContent>
                <Typography variant="h3" gutterBottom>Holdings</Typography>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Symbol</TableCell><TableCell align="right">Qty</TableCell>
                      <TableCell align="right">Avg cost</TableCell><TableCell align="right">LTP</TableCell>
                      <TableCell align="right">Value</TableCell><TableCell align="right">Unrealised</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {d.holdings.map((h: any) => (
                      <TableRow key={h.symbol}>
                        <TableCell>{h.symbol}</TableCell>
                        <TableCell align="right">{h.quantity}</TableCell>
                        <TableCell align="right">{formatINR(h.avg_cost)}</TableCell>
                        <TableCell align="right">{formatINR(h.last_price)}</TableCell>
                        <TableCell align="right">{humanizeINR(h.market_value)}</TableCell>
                        <TableCell align="right"><ChangeValue change={h.unrealized_pnl} changePct={h.unrealized_pnl_pct} /></TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </Grid>

          <Grid item xs={12} md={4}>
            <Card variant="outlined" sx={{ mb: 2 }}>
              <CardContent>
                <Typography variant="h3" gutterBottom>Risk</Typography>
                {d.risk?.annualized_volatility_pct != null ? (
                  <Table size="small">
                    <TableBody>
                      <TableRow><TableCell>Volatility (ann.)</TableCell><TableCell align="right">{d.risk.annualized_volatility_pct}%</TableCell></TableRow>
                      <TableRow><TableCell>Sharpe</TableCell><TableCell align="right">{d.risk.sharpe_ratio}</TableCell></TableRow>
                      <TableRow><TableCell>Sortino</TableCell><TableCell align="right">{d.risk.sortino_ratio}</TableCell></TableRow>
                      <TableRow><TableCell>Beta</TableCell><TableCell align="right">{d.risk.beta ?? '—'}</TableCell></TableRow>
                      <TableRow><TableCell>VaR (1d, 95%)</TableCell><TableCell align="right">{d.risk.value_at_risk_1d_95_pct}%</TableCell></TableRow>
                    </TableBody>
                  </Table>
                ) : <Typography color="text.secondary">{d.risk?.note ?? 'No risk data.'}</Typography>}
                {d.risk?.limitations && <Alert severity="warning" sx={{ mt: 1 }}>{d.risk.limitations}</Alert>}
              </CardContent>
            </Card>

            <Card variant="outlined">
              <CardContent>
                <Typography variant="h3" gutterBottom>Add transaction</Typography>
                <Stack spacing={1.5}>
                  <TextField size="small" label="Symbol" value={txn.symbol} onChange={(e) => setTxn({ ...txn, symbol: e.target.value.toUpperCase() })} />
                  <Select size="small" value={txn.txn_type} onChange={(e) => setTxn({ ...txn, txn_type: e.target.value })}>
                    {['buy', 'sell', 'dividend', 'split', 'bonus'].map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
                  </Select>
                  <TextField size="small" label="Quantity" type="number" value={txn.quantity} onChange={(e) => setTxn({ ...txn, quantity: Number(e.target.value) })} />
                  <TextField size="small" label="Price" type="number" value={txn.price} onChange={(e) => setTxn({ ...txn, price: Number(e.target.value) })} />
                  <TextField size="small" label="Trade date" type="date" value={txn.trade_date} onChange={(e) => setTxn({ ...txn, trade_date: e.target.value })} />
                  <Button variant="contained" onClick={addTxn}>Add</Button>
                  <Button variant="outlined" component="label">
                    Import CSV
                    <input hidden type="file" accept=".csv" onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
                  </Button>
                </Stack>
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}
    </Box>
  );
}

function Metric({ label, value, node }: { label: string; value?: string; node?: React.ReactNode }) {
  return (
    <Grid item xs={6} sm={4}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="h3" sx={{ fontSize: '1.1rem' }}>{node ?? value}</Typography>
    </Grid>
  );
}
