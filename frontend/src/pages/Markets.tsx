import {
  Box, Card, CardContent, Grid, Skeleton, Table, TableBody, TableCell, TableHead,
  TableRow, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import ChangeValue from '@/components/ChangeValue';
import ProvenanceChip from '@/components/ProvenanceChip';
import SectorHeatmap from '@/components/SectorHeatmap';
import { useBreadth, useHeatmap, useIndices, useMacro } from '@/api/queries';
import { formatNumberIN } from '@/lib/format';

export default function Markets() {
  const indices = useIndices();
  const heatmap = useHeatmap();
  const breadth = useBreadth();
  const macro = useMacro();

  return (
    <Box>
      <PageHeader title="Markets" subtitle="Indices, breadth, sector heat map and macro indicators." />

      <Card variant="outlined" sx={{ mb: 2 }}>
        <CardContent>
          <Typography variant="h3" gutterBottom>Indices</Typography>
          {indices.isLoading ? (
            <Skeleton height={200} />
          ) : (
            <Table size="small" aria-label="Indices">
              <TableHead>
                <TableRow>
                  <TableCell>Index</TableCell>
                  <TableCell align="right">Value</TableCell>
                  <TableCell align="right">Change</TableCell>
                  <TableCell align="right">Open</TableCell>
                  <TableCell align="right">High</TableCell>
                  <TableCell align="right">Low</TableCell>
                  <TableCell align="right">Adv/Dec</TableCell>
                  <TableCell>Source</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {indices.data?.map((i) => (
                  <TableRow key={i.code} hover>
                    <TableCell>{i.name}</TableCell>
                    <TableCell align="right">{formatNumberIN(i.value)}</TableCell>
                    <TableCell align="right"><ChangeValue change={i.change} changePct={i.change_pct} /></TableCell>
                    <TableCell align="right">{formatNumberIN(i.open)}</TableCell>
                    <TableCell align="right">{formatNumberIN(i.high)}</TableCell>
                    <TableCell align="right">{formatNumberIN(i.low)}</TableCell>
                    <TableCell align="right">{i.advances ?? '—'}/{i.declines ?? '—'}</TableCell>
                    <TableCell><ProvenanceChip provenance={i.provenance} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Grid container spacing={2}>
        <Grid item xs={12} md={8}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Sector heat map</Typography>
              {heatmap.isLoading ? <Skeleton height={360} /> : <SectorHeatmap cells={heatmap.data?.cells ?? []} />}
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card variant="outlined" sx={{ mb: 2 }}>
            <CardContent>
              <Typography variant="h3" gutterBottom>Market breadth</Typography>
              {breadth.data && (
                <Box>
                  <Typography>Advances: {breadth.data.advances}</Typography>
                  <Typography>Declines: {breadth.data.declines}</Typography>
                  <Typography>Unchanged: {breadth.data.unchanged}</Typography>
                  <Typography>A/D ratio: {breadth.data.advance_decline_ratio}</Typography>
                  <Typography>52w highs: {breadth.data.new_highs_52w}</Typography>
                  <Typography>52w lows: {breadth.data.new_lows_52w}</Typography>
                </Box>
              )}
            </CardContent>
          </Card>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Macro &amp; RBI</Typography>
              {macro.data?.indicators?.map((m: { code: string; name: string; value: number; unit: string }) => (
                <Box key={m.code} sx={{ display: 'flex', justifyContent: 'space-between' }}>
                  <Typography variant="body2">{m.name}</Typography>
                  <Typography variant="body2" fontWeight={600}>{m.value}{m.unit === '%' ? '%' : ` ${m.unit}`}</Typography>
                </Box>
              ))}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
