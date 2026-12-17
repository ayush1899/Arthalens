import { Chip, Tooltip } from '@mui/material';
import { useMeta } from '@/api/queries';

// Global badge shown in the app bar on every screen so DEMO/DELAYED/LIVE can
// never be confused. Driven by /api/meta.
export default function DataModeBadge() {
  const { data } = useMeta();
  if (!data) return null;
  const mode = data.data_mode;
  const color = mode === 'LIVE' ? 'success' : 'warning';
  const text =
    mode === 'DEMO'
      ? 'DEMO DATA'
      : mode === 'DELAYED'
        ? 'DELAYED DATA'
        : 'LIVE DATA';
  return (
    <Tooltip title={data.disclaimers?.mode ?? ''} arrow>
      <Chip
        color={color}
        label={text}
        size="small"
        sx={{ fontWeight: 700, letterSpacing: 0.4 }}
        aria-label={`Data mode: ${text}`}
      />
    </Tooltip>
  );
}
