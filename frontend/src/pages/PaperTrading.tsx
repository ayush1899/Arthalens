import { useState } from 'react';
import {
  Alert, Box, Button, Card, CardContent, Chip, Grid, MenuItem, Select, Stack, Table,
  TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import PageHeader from '@/components/PageHeader';
import { usePaperAccount, usePaperOrders } from '@/api/queries';
import { api, apiErrorMessage } from '@/api/client';
import { formatINR } from '@/lib/format';

export default function PaperTrading() {
  const qc = useQueryClient();
  const account = usePaperAccount();
  const orders = usePaperOrders();
  const [order, setOrder] = useState({ symbol: 'RELIANCE', side: 'buy', order_type: 'market', quantity: 10, limit_price: 0, enforce_market_hours: false });
  const [preview, setPreview] = useState<any>(null);
  const [error, setError] = useState('');

  const doPreview = async () => {
    const resp = await api.post('/paper/preview', { side: order.side, quantity: order.quantity, price: order.limit_price || 1000 });
    setPreview(resp.data);
  };
  const place = async () => {
    setError('');
    try {
      const body: any = { ...order };
      if (order.order_type !== 'limit') delete body.limit_price;
      await api.post('/paper/orders', body, { headers: { 'Idempotency-Key': crypto.randomUUID() } });
      qc.invalidateQueries({ queryKey: ['paper-account'] });
      qc.invalidateQueries({ queryKey: ['paper-orders'] });
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  };

  return (
    <Box>
      <PageHeader title="Paper Trading" subtitle="Virtual money only. No real orders are ever placed." />
      <Alert severity="info" sx={{ mb: 2 }}>
        Real-money execution is disabled. This simulates fills, slippage and Indian charges with virtual cash.
      </Alert>

      {account.data?.valuation_complete === false && <Alert severity="warning">Some marks are missing or stale. Total equity is unavailable.</Alert>}
      {account.data?.reconciliation?.issues?.length > 0 && <Alert severity="error">Paper ledger discrepancies detected. Review fills before trading.</Alert>}
      {account.data?.realized_pnl != null && <Typography sx={{mb:2}}>
        Realised P&amp;L {formatINR(account.data.realized_pnl)} | Unrealised P&amp;L {account.data.unrealized_pnl == null ? 'Unavailable' : formatINR(account.data.unrealized_pnl)}
      </Typography>}
      <Grid container spacing={2}>
        <Grid item xs={12} md={5}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Place order</Typography>
              {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
              <Stack spacing={1.5}>
                <TextField size="small" label="Symbol" value={order.symbol} onChange={(e) => setOrder({ ...order, symbol: e.target.value.toUpperCase() })} />
                <Select size="small" value={order.side} onChange={(e) => setOrder({ ...order, side: e.target.value })}>
                  <MenuItem value="buy">Buy</MenuItem><MenuItem value="sell">Sell</MenuItem>
                </Select>
                <Select size="small" value={order.order_type} onChange={(e) => setOrder({ ...order, order_type: e.target.value })}>
                  <MenuItem value="market">Market</MenuItem><MenuItem value="limit">Limit</MenuItem>
                </Select>
                <TextField size="small" label="Quantity" type="number" value={order.quantity} onChange={(e) => setOrder({ ...order, quantity: Number(e.target.value) })} />
                {order.order_type === 'limit' && (
                  <TextField size="small" label="Limit price" type="number" value={order.limit_price} onChange={(e) => setOrder({ ...order, limit_price: Number(e.target.value) })} />
                )}
                <Stack direction="row" spacing={1}>
                  <Button variant="outlined" onClick={doPreview}>Preview charges</Button>
                  <Button variant="contained" onClick={place}>Place paper order</Button>
                </Stack>
              </Stack>
              {preview && (
                <Alert severity="info" sx={{ mt: 2 }}>
                  Turnover {formatINR(preview.turnover)} · charges {formatINR(preview.charges.total)}
                  {' '}(STT {formatINR(preview.charges.stt)}, stamp {formatINR(preview.charges.stamp_duty)})
                </Alert>
              )}
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={7}>
          <Card variant="outlined" sx={{ mb: 2 }}>
            <CardContent>
              <Typography variant="h3" gutterBottom>Account</Typography>
              {account.data && (
                <Stack direction="row" spacing={3}>
                  <Metric label="Cash" value={formatINR(account.data.cash_balance)} />
                  <Metric label="Equity" value={account.data.equity == null ? "Unavailable" : formatINR(account.data.equity)} />
                  <Metric label="Start" value={formatINR(account.data.starting_cash)} />
                </Stack>
              )}
              <Table size="small" sx={{ mt: 2 }}>
                <TableHead><TableRow><TableCell>Symbol</TableCell><TableCell align="right">Qty</TableCell><TableCell align="right">Avg</TableCell><TableCell align="right">LTP</TableCell><TableCell align="right">Value</TableCell></TableRow></TableHead>
                <TableBody>
                  {account.data?.positions?.map((p: any) => (
                    <TableRow key={p.symbol}>
                      <TableCell>{p.symbol}</TableCell><TableCell align="right">{p.quantity}</TableCell>
                      <TableCell align="right">{formatINR(p.avg_cost)}</TableCell><TableCell align="right">{p.last_price == null ? p.quote_status : formatINR(p.last_price)}</TableCell>
                      <TableCell align="right">{p.market_value == null ? "Unavailable" : formatINR(p.market_value)}</TableCell>
                    </TableRow>
                  ))}
                  {account.data?.positions?.length === 0 && <TableRow><TableCell colSpan={5}><Typography color="text.secondary">No open positions.</Typography></TableCell></TableRow>}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Order history</Typography>
              <Table size="small">
                <TableHead><TableRow><TableCell>Symbol</TableCell><TableCell>Side</TableCell><TableCell>Type</TableCell><TableCell align="right">Qty</TableCell><TableCell>Status</TableCell><TableCell align="right">Charges</TableCell></TableRow></TableHead>
                <TableBody>
                  {orders.data?.map((o: any) => (
                    <TableRow key={o.id}>
                      <TableCell>{o.symbol}</TableCell><TableCell>{o.side}</TableCell><TableCell>{o.order_type}</TableCell>
                      <TableCell align="right">{o.quantity}</TableCell>
                      <TableCell><Chip size="small" label={o.status} color={o.status === 'filled' ? 'success' : o.status === 'rejected' ? 'error' : 'default'} /></TableCell>
                      <TableCell align="right">{formatINR(o.total_charges)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="h3" sx={{ fontSize: '1.1rem' }}>{value}</Typography>
    </Box>
  );
}
