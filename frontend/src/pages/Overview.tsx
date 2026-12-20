import { Link as RouterLink } from 'react-router-dom';
import {
  Alert, Box, Card, CardActionArea, CardContent, Chip, Grid, Skeleton, Typography,
} from '@mui/material';
import { PriceLens, Breadth } from '@/components/MarketPulse';
import PageHeader from '@/components/PageHeader';
import ChangeValue from '@/components/ChangeValue';
import ProvenanceChip from '@/components/ProvenanceChip';
import { useIndices, useMarketStatus, useMeta, useMovers } from '@/api/queries';
import { formatNumberIN } from '@/lib/format';
import type { IndexDTO, QuoteDTO } from '@/api/types';

export default function Overview() {
  const meta = useMeta();
  const indices = useIndices();
  const status = useMarketStatus();
  const movers = useMovers();
  const symbols = Array.from(new Set<string>([...(movers.data?.gainers ?? []), ...(movers.data?.losers ?? [])]
    .map((q: QuoteDTO) => q.symbol)));


  return (
    <Box>
      <PageHeader
        title="Overview"
        subtitle="Indian markets · Educational research only"
        action={status.data && (
          <Chip
            label={`Market: ${status.data.state}`}
            color={status.data.state === 'open' ? 'success' : 'default'}
            aria-label={`Market status ${status.data.state}`}
          />
        )}
      />

      {meta.data?.is_demo && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          {meta.data.disclaimers.mode}
        </Alert>
      )}

      {(indices.isError || movers.isError) && <Alert severity="error" sx={{ mb: 2 }}>Some market data could not be loaded.</Alert>}
      <Box component="section" aria-label="Index snapshots" sx={{
        display: 'grid', gridAutoFlow: 'column', gridAutoColumns: { xs: 'minmax(210px, 82%)', sm: 'minmax(215px, 1fr)' },
        gap: 1.5, overflowX: 'auto', scrollSnapType: 'x proximity', pb: 1, scrollbarWidth: 'thin',
        '& > *': { scrollSnapAlign: 'start' },
      }}>
        {indices.isLoading &&
          Array.from({ length: 5 }).map((_, i) => (
            <Box key={i}>
              <Skeleton variant="rounded" height={120} />
            </Box>
          ))}
        {indices.data?.map((idx: IndexDTO) => (
          <Box key={idx.code}>
            <Card variant="outlined" sx={{ height: '100%' }}>
              <CardActionArea component={RouterLink} to="/markets">
                <CardContent>
                  <Typography variant="overline" color="text.secondary">
                    {idx.name}
                  </Typography>
                  <Typography variant="h3" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {formatNumberIN(idx.value)}
                  </Typography>
                  <ChangeValue change={idx.change} changePct={idx.change_pct} />
                  {idx.high != null && idx.low != null && idx.high > idx.low && (
                    <Box my={1.25} aria-label="Position in daily range">
                      <Box sx={{ height: 5, borderRadius: 2, bgcolor: 'action.hover', position: 'relative' }}>
                        <Box sx={{ position: 'absolute', top: -2, height: 9, width: 9, borderRadius: '50%',
                          bgcolor: idx.change_pct >= 0 ? 'success.main' : 'error.main',
                          left: Math.max(0, Math.min(100, 100 * (idx.value - idx.low) / (idx.high - idx.low))) + '%',
                          transform: 'translateX(-50%)' }} />
                      </Box>
                      <Box display="flex" justifyContent="space-between" mt={0.6}>
                        <Typography variant="caption" color="text.secondary">L {formatNumberIN(idx.low)}</Typography>
                        <Typography variant="caption" color="text.secondary">H {formatNumberIN(idx.high)}</Typography>
                      </Box>
                    </Box>
                  )}
                  <Box mt={1}>
                    <ProvenanceChip provenance={idx.provenance} />
                  </Box>
                </CardContent>
              </CardActionArea>
            </Card>
          </Box>
        ))}
      </Box>

      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'minmax(0, 1fr) 245px', lg: 'minmax(0, 2fr) minmax(280px, 1fr)' }, gap: 2, mt: 2 }}>
        <PriceLens symbols={symbols} />
        <Breadth indices={indices.data ?? []} />
      </Box>
      <Grid container spacing={2} sx={{ mt: 0.5 }}>
        <Grid item xs={12} md={6}>
          <MoversCard title="Top gainers" items={movers.data?.gainers} loading={movers.isLoading} />
        </Grid>
        <Grid item xs={12} md={6}>
          <MoversCard title="Top losers" items={movers.data?.losers} loading={movers.isLoading} />
        </Grid>
      </Grid>
    </Box>
  );
}

function MoversCard({ title, items, loading }: { title: string; items?: QuoteDTO[]; loading: boolean }) {
  return (
    <Card variant="outlined">
      <CardContent>
        <Typography variant="h3" gutterBottom>{title}</Typography>
        {loading && <Skeleton height={160} />}
        {items?.length === 0 && <Typography color="text.secondary">No data.</Typography>}
        {items?.map((q) => (
          <Box
            key={q.exchange + q.symbol}
            sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1, justifyContent: 'space-between', py: 1.25, borderBottom: '1px solid', borderColor: 'divider' }}
          >
            <RouterLink to={`/stocks/${encodeURIComponent(q.symbol)}`} style={{ textDecoration: 'none', color: 'inherit', fontWeight: 600 }}>
              {q.symbol}
            </RouterLink>
            <Box sx={{ display: 'flex', gap: 2 }}>
              <span style={{ fontVariantNumeric: 'tabular-nums' }}>{formatNumberIN(q.last_price)}</span>
              <ChangeValue changePct={q.change_pct} showValue={false} />
            </Box>
          </Box>
        ))}
      </CardContent>
    </Card>
  );
}
