import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Box, Card, CardActionArea, CardContent, Grid, TextField, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import { useStockSearch } from '@/api/queries';

export default function Stocks() {
  const [q, setQ] = useState('');
  const { data } = useStockSearch(q);

  return (
    <Box>
      <PageHeader title="Stocks" subtitle="Search NSE/BSE equities (demo universe)." />
      <TextField
        label="Search by symbol or company"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        fullWidth
        sx={{ mb: 2 }}
        inputProps={{ 'aria-label': 'Search stocks' }}
      />
      <Grid container spacing={2}>
        {data?.results?.map((r: { symbol: string; name: string; sector: string; exchange: string }) => (
          <Grid item xs={12} sm={6} md={4} key={r.symbol}>
            <Card variant="outlined">
              <CardActionArea component={RouterLink} to={`/stocks/${r.symbol}`}>
                <CardContent>
                  <Typography variant="h3">{r.symbol}</Typography>
                  <Typography variant="body2" color="text.secondary" noWrap>{r.name}</Typography>
                  <Typography variant="caption">{r.sector} · {r.exchange}</Typography>
                </CardContent>
              </CardActionArea>
            </Card>
          </Grid>
        ))}
        {data?.results?.length === 0 && (
          <Grid item xs={12}><Typography color="text.secondary">No matches.</Typography></Grid>
        )}
      </Grid>
    </Box>
  );
}
