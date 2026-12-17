import {
  Alert, Box, Card, CardContent, Grid, Skeleton, Table, TableBody, TableCell, TableHead,
  TableRow, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import ProvenanceChip from '@/components/ProvenanceChip';
import { useGold } from '@/api/queries';
import { formatINR } from '@/lib/format';

export default function Gold() {
  const { data, isLoading } = useGold();

  return (
    <Box>
      <PageHeader title="Gold & Precious Metals" subtitle="Benchmark prices — distinct from retail/jeweller quotes." />
      {isLoading ? (
        <Skeleton height={240} />
      ) : (
        <Grid container spacing={2}>
          <Grid item xs={12} md={8}>
            <Card variant="outlined">
              <CardContent>
                <Typography variant="h3" gutterBottom>Prices</Typography>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Metal</TableCell>
                      <TableCell>Kind</TableCell>
                      <TableCell>Purity</TableCell>
                      <TableCell align="right">Per gram</TableCell>
                      <TableCell align="right">Per 10g</TableCell>
                      <TableCell>Source</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {data?.prices?.map((p: any, i: number) => (
                      <TableRow key={i}>
                        <TableCell>{p.metal}</TableCell>
                        <TableCell>{p.price_kind}</TableCell>
                        <TableCell>{p.purity}</TableCell>
                        <TableCell align="right">{formatINR(p.price_per_gram)}</TableCell>
                        <TableCell align="right">{formatINR(p.price_per_10g)}</TableCell>
                        <TableCell><ProvenanceChip provenance={p.provenance} /></TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <Alert severity="info" sx={{ mt: 2 }}>{data?.tax_context}</Alert>
              </CardContent>
            </Card>
          </Grid>
          <Grid item xs={12} md={4}>
            <Card variant="outlined">
              <CardContent>
                <Typography variant="h3" gutterBottom>Price kinds explained</Typography>
                {data && Object.entries(data.price_kinds_explained).map(([k, v]) => (
                  <Box key={k} sx={{ mb: 1 }}>
                    <Typography variant="subtitle2">{k}</Typography>
                    <Typography variant="body2" color="text.secondary">{v as string}</Typography>
                  </Box>
                ))}
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}
    </Box>
  );
}
