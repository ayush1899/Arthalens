import { Chip, Tooltip, Typography } from '@mui/material';
import type { Provenance } from '@/api/types';
import { formatIST, relativeTimeIST } from '@/lib/format';

const MODE_COLOR: Record<string, 'default' | 'warning' | 'success'> = {
  DEMO: 'warning',
  DELAYED: 'warning',
  LIVE: 'success',
};

function label(p: Provenance): string {
  if (p.mode === 'LIVE') return p.is_stale ? 'LIVE · STALE' : 'LIVE';
  if (p.mode === 'DELAYED') {
    const delay = p.delay_seconds ? ` ~${Math.round(p.delay_seconds / 60)}m` : ' · lag unspecified';
    return `DELAYED${delay}${p.is_stale ? ' · STALE' : ''}`;
  }
  return `DEMO${p.is_stale ? ' · STALE' : ''}`;
}

export default function ProvenanceChip({ provenance }: { provenance?: Provenance }) {
  if (!provenance) return null;
  const tip = (
    <div>
      <Typography variant="caption" display="block">
        Provider: {provenance.provider_name}
      </Typography>
      <Typography variant="caption" display="block">
        Source: {provenance.exchange_or_institution ?? '—'}
      </Typography>
      <Typography variant="caption" display="block">
        Class: {provenance.data_class} {provenance.delay_seconds ? `(+${provenance.delay_seconds}s)` : ''}
      </Typography>
      <Typography variant="caption" display="block">
        Licence: {provenance.licence}
      </Typography>
      <Typography variant="caption" display="block">
        Market time: {formatIST(provenance.market_timestamp)}
      </Typography>
      <Typography variant="caption" display="block">
        Retrieved: {relativeTimeIST(provenance.retrieved_at)}
      </Typography>
      {provenance.staleness_reason && (
        <Typography variant="caption" display="block">
          Stale: {provenance.staleness_reason}
        </Typography>
      )}
    </div>
  );
  return (
    <Tooltip title={tip} arrow>
      <Chip
        size="small"
        variant="outlined"
        color={MODE_COLOR[provenance.mode] ?? 'default'}
        label={label(provenance)}
        sx={{ fontWeight: 600 }}
      />
    </Tooltip>
  );
}
