import { useState } from 'react';
import {
  Box, Button, Card, CardContent, IconButton, MenuItem, Select, Stack, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import { useQueryClient } from '@tanstack/react-query';
import PageHeader from '@/components/PageHeader';
import ChangeValue from '@/components/ChangeValue';
import { useWatchlist, useWatchlists } from '@/api/queries';
import { api } from '@/api/client';
import { formatINR } from '@/lib/format';

export default function Watchlists() {
  const qc = useQueryClient();
  const lists = useWatchlists();
  const [selected, setSelected] = useState('');
  const activeId = selected || lists.data?.[0]?.id || '';
  const detail = useWatchlist(activeId);
  const [newName, setNewName] = useState('');
  const [symbol, setSymbol] = useState('');

  const create = async () => {
    if (!newName) return;
    await api.post('/watchlists', { name: newName });
    setNewName('');
    qc.invalidateQueries({ queryKey: ['watchlists'] });
  };
  const addItem = async () => {
    if (!symbol) return;
    await api.post(`/watchlists/${activeId}/items`, { symbol });
    setSymbol('');
    qc.invalidateQueries({ queryKey: ['watchlist', activeId] });
  };
  const removeItem = async (id: number) => {
    await api.delete(`/watchlists/${activeId}/items/${id}`);
    qc.invalidateQueries({ queryKey: ['watchlist', activeId] });
  };

  return (
    <Box>
      <PageHeader title="Watchlists" subtitle="Track symbols with live demo quotes." />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2 }}>
        <Select size="small" value={activeId} displayEmpty sx={{ minWidth: 200 }}
          onChange={(e) => setSelected(e.target.value)}>
          {lists.data?.length === 0 && <MenuItem value="">No watchlists</MenuItem>}
          {lists.data?.map((w: { id: string; name: string }) => <MenuItem key={w.id} value={w.id}>{w.name}</MenuItem>)}
        </Select>
        <TextField size="small" label="New watchlist" value={newName} onChange={(e) => setNewName(e.target.value)} />
        <Button variant="contained" onClick={create}>Create</Button>
      </Stack>

      {activeId && (
        <Card variant="outlined">
          <CardContent>
            <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
              <TextField size="small" label="Add symbol" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} />
              <Button variant="outlined" onClick={addItem}>Add</Button>
            </Stack>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Symbol</TableCell><TableCell align="right">Price</TableCell>
                  <TableCell align="right">Change</TableCell><TableCell />
                </TableRow>
              </TableHead>
              <TableBody>
                {detail.data?.items?.map((it: any) => (
                  <TableRow key={it.id}>
                    <TableCell>{it.symbol}</TableCell>
                    <TableCell align="right">{formatINR(it.quote?.last_price)}</TableCell>
                    <TableCell align="right"><ChangeValue changePct={it.quote?.change_pct} showValue={false} /></TableCell>
                    <TableCell align="right">
                      <IconButton size="small" aria-label={`Remove ${it.symbol}`} onClick={() => removeItem(it.id)}>
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </TableCell>
                  </TableRow>
                ))}
                {detail.data?.items?.length === 0 && (
                  <TableRow><TableCell colSpan={4}><Typography color="text.secondary">Empty — add a symbol.</Typography></TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </Box>
  );
}
