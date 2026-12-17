import { Box } from '@mui/material';
import { direction, directionGlyph, directionLabel } from '@/lib/a11y';
import { formatPct, formatNumberIN } from '@/lib/format';

interface Props {
  change?: number | null;
  changePct?: number | null;
  showValue?: boolean;
}

// Communicates gains/losses with a glyph + sign + colour + screen-reader label
// (never colour alone), per the accessibility requirement.
export default function ChangeValue({ change, changePct, showValue = true }: Props) {
  const dir = direction(changePct ?? change ?? 0);
  const color =
    dir === 'up' ? 'success.main' : dir === 'down' ? 'error.main' : 'text.secondary';
  const glyph = directionGlyph(dir);
  const label = directionLabel(dir);

  return (
    <Box
      component="span"
      sx={{ color, fontVariantNumeric: 'tabular-nums', fontWeight: 600, whiteSpace: 'nowrap' }}
      aria-label={`${label} ${changePct != null ? formatPct(changePct) : ''}`}
    >
      <span aria-hidden="true">{glyph} </span>
      {showValue && change != null ? `${formatNumberIN(change)} ` : ''}
      {changePct != null ? `(${formatPct(changePct)})` : ''}
    </Box>
  );
}
