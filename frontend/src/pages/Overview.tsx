import { Link as RouterLink } from 'react-router-dom';
import {
  Alert, Box, Card, CardActionArea, CardContent, Chip, Grid, Skeleton, Typography,
} from '@mui/material';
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

  return (
    <Box>
      <PageHeader
        title="Overview"
        subtitle="Indian markets at a glance — educational research, not investment advice."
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

      <Grid container spacing={2}>
        {indices.isLoading &&
          Array.from({ length: 5 }).map((_, i) => (
            <Grid item xs={12} sm={6} md={4} lg={2.4} key={i}>
              <Skeleton variant="rounded" height={120} />
            </Grid>
          ))}
        {indices.data?.map((idx: IndexDTO) => (
          <Grid item xs={12} sm={6} md={4} lg={2.4} key={idx.code}>
            <Card variant="outlined">
              <CardActionArea component={RouterLink} to="/markets">
                <CardContent>
                  <Typography variant="overline" color="text.secondary">
                    {idx.name}
                  </Typography>
                  <Typography variant="h3" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {formatNumberIN(idx.value)}
                  </Typography>
                  <ChangeValue change={idx.change} changePct={idx.change_pct} />
                  <Box mt={1}>
                    <ProvenanceChip provenance={idx.provenance} />
                  </Box>
                </CardContent>
              </CardActionArea>
            </Card>
          </Grid>
        ))}
      </Grid>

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
            key={q.symbol}
            sx={{ display: 'flex', justifyContent: 'space-between', py: 0.75, borderBottom: '1px solid', borderColor: 'divider' }}
          >
            <RouterLink to={`/stocks/${q.symbol}`} style={{ textDecoration: 'none', color: 'inherit', fontWeight: 600 }}>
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
