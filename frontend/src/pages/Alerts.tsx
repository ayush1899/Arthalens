import { useState } from 'react';
import {
  Box, Button, Card, CardContent, Chip, IconButton, MenuItem, Select, Stack, Table,
  TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import { useQueryClient } from '@tanstack/react-query';
import PageHeader from '@/components/PageHeader';
import { useAlerts } from '@/api/queries';
import { api } from '@/api/client';

export default function Alerts() {
  const qc = useQueryClient();
  const alerts = useAlerts();
  const [form, setForm] = useState({ alert_type: 'price', symbol: 'RELIANCE', op: '>', field: 'last_price', value: 1300 });

  const create = async () => {
    await api.post('/alerts', {
      alert_type: form.alert_type,
      symbol: form.symbol,
      condition: { op: form.op, field: form.field, value: form.value },
    });
    qc.invalidateQueries({ queryKey: ['alerts'] });
  };
  const remove = async (id: string) => {
    await api.delete(`/alerts/${id}`);
    qc.invalidateQueries({ queryKey: ['alerts'] });
  };
  const test = async (id: string) => {
    const resp = await api.post(`/alerts/${id}/test`);
    alert(resp.data.triggered ? 'Condition is currently TRUE' : 'Condition is currently false');
  };

  return (
    <Box>
      <PageHeader title="Alerts" subtitle="Price, volume, filing, news and risk alerts (evaluated by the scheduler)." />
      <Card variant="outlined" sx={{ mb: 2 }}>
        <CardContent>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} alignItems="center" flexWrap="wrap">
            <Select size="small" value={form.alert_type} onChange={(e) => setForm({ ...form, alert_type: e.target.value })}>
              {['price', 'volume', 'filing', 'news', 'risk'].map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
            </Select>
            <TextField size="small" label="Symbol" value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value.toUpperCase() })} />
            <Select size="small" value={form.op} onChange={(e) => setForm({ ...form, op: e.target.value })}>
              {['>', '>=', '<', '<='].map((o) => <MenuItem key={o} value={o}>{o}</MenuItem>)}
            </Select>
            <TextField size="small" label="Field" value={form.field} onChange={(e) => setForm({ ...form, field: e.target.value })} />
            <TextField size="small" label="Value" type="number" value={form.value} onChange={(e) => setForm({ ...form, value: Number(e.target.value) })} />
            <Button variant="contained" onClick={create}>Add alert</Button>
          </Stack>
        </CardContent>
      </Card>

      <Card variant="outlined">
        <CardContent>
          <Table size="small">
            <TableHead>
              <TableRow><TableCell>Type</TableCell><TableCell>Symbol</TableCell><TableCell>Condition</TableCell><TableCell>Triggers</TableCell><TableCell /></TableRow>
            </TableHead>
            <TableBody>
              {alerts.data?.map((a: any) => (
                <TableRow key={a.id}>
                  <TableCell><Chip size="small" label={a.alert_type} /></TableCell>
                  <TableCell>{a.symbol}</TableCell>
                  <TableCell>{a.condition?.field} {a.condition?.op} {a.condition?.value}</TableCell>
                  <TableCell>{a.trigger_count}</TableCell>
                  <TableCell align="right">
                    <Button size="small" onClick={() => test(a.id)}>Test</Button>
                    <IconButton size="small" aria-label="Delete alert" onClick={() => remove(a.id)}><DeleteIcon fontSize="small" /></IconButton>
                  </TableCell>
                </TableRow>
              ))}
              {alerts.data?.length === 0 && <TableRow><TableCell colSpan={5}><Typography color="text.secondary">No alerts yet.</Typography></TableCell></TableRow>}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </Box>
  );
}
