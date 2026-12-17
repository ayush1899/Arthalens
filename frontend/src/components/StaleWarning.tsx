import { Alert } from '@mui/material';
import type { Provenance } from '@/api/types';

// Never let an old value look current: show a prominent warning when stale.
export default function StaleWarning({ provenance }: { provenance?: Provenance }) {
  if (!provenance?.is_stale) return null;
  return (
    <Alert severity="warning" sx={{ my: 1 }} role="status">
      This data is stale{provenance.staleness_reason ? `: ${provenance.staleness_reason}` : ''}. It
      may not reflect the current market.
    </Alert>
  );
}
