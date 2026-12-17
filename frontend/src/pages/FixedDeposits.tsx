import { useState } from 'react';
import {
  Alert, Box, Button, Card, CardContent, Grid, Skeleton, Stack, Switch, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Typography, FormControlLabel,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import ProvenanceChip from '@/components/ProvenanceChip';
import { useFd } from '@/api/queries';
import { api } from '@/api/client';
import { formatINR, formatIST } from '@/lib/format';

export default function FixedDeposits() {
  const [amount, setAmount] = useState(100000);
  const [senior, setSenior] = useState(false);
  const { data, isLoading } = useFd({ amount, senior, tax_slab: 30 });

  const [calc, setCalc] = useState({ principal: 100000, annual_rate_pct: 7, tenure_days: 365 });
  const [calcResult, setCalcResult] = useState<any>(null);

  const runCalc = async () => {
    const resp = await api.post('/fd/calculate', calc);
    setCalcResult(resp.data);
  };

  return (
    <Box>
      <PageHeader
        title="Fixed Deposits"
        subtitle="Ranked by a composite of rate, safety, insurance and penalty — not headline rate alone."
      />

      <Grid container spacing={2}>
        <Grid item xs={12} md={8}>
          <Card variant="outlined">
            <CardContent>
              <Stack direction="row" spacing={2} sx={{ mb: 2, alignItems: 'center' }}>
                <TextField
                  label="Deposit amount (₹)" type="number" size="small" value={amount}
                  onChange={(e) => setAmount(Number(e.target.value))}
                />
                <FormControlLabel
                  control={<Switch checked={senior} onChange={(e) => setSenior(e.target.checked)} />}
                  label="Senior citizen"
                />
              </Stack>
              {isLoading ? (
                <Skeleton height={300} />
              ) : (
                <>
                  <Alert severity="info" sx={{ mb: 2 }}>{data?.assumptions?.ranking_note}</Alert>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Bank</TableCell>
                        <TableCell>Type</TableCell>
                        <TableCell align="right">Rate</TableCell>
                        <TableCell align="right">Maturity</TableCell>
                        <TableCell align="right">Score</TableCell>
                        <TableCell>Insured</TableCell>
                        <TableCell>Verified</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {data?.items?.map((p: any, i: number) => (
                        <TableRow key={i} hover>
                          <TableCell>{p.bank_name}</TableCell>
                          <TableCell>{p.bank_category}</TableCell>
                          <TableCell align="right">{p.applied_rate}%</TableCell>
                          <TableCell align="right">{formatINR(p.maturity_amount)}</TableCell>
                          <TableCell align="right">{(p.ranking.score * 100).toFixed(0)}</TableCell>
                          <TableCell>{p.ranking.insured_fully ? 'Full' : 'Partial'}</TableCell>
                          <TableCell><ProvenanceChip provenance={p.provenance} /></TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  {data?.items?.[0] && (
                    <Typography variant="caption" color="text.secondary">
                      Rates effective {formatIST(data.items[0].effective_date, false)}. DICGC insures up to ₹5,00,000 per depositor per bank.
                    </Typography>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={4}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Calculator</Typography>
              <Stack spacing={2}>
                <TextField label="Principal (₹)" type="number" size="small"
                  value={calc.principal} onChange={(e) => setCalc({ ...calc, principal: Number(e.target.value) })} />
                <TextField label="Annual rate (%)" type="number" size="small"
                  value={calc.annual_rate_pct} onChange={(e) => setCalc({ ...calc, annual_rate_pct: Number(e.target.value) })} />
                <TextField label="Tenure (days)" type="number" size="small"
                  value={calc.tenure_days} onChange={(e) => setCalc({ ...calc, tenure_days: Number(e.target.value) })} />
                <Button variant="contained" onClick={runCalc}>Calculate</Button>
              </Stack>
              {calcResult && (
                <Table size="small" sx={{ mt: 2 }}>
                  <TableBody>
                    <TableRow><TableCell>Maturity</TableCell><TableCell align="right">{formatINR(calcResult.maturity_amount)}</TableCell></TableRow>
                    <TableRow><TableCell>Interest</TableCell><TableCell align="right">{formatINR(calcResult.interest)}</TableCell></TableRow>
                    <TableRow><TableCell>Post-tax maturity</TableCell><TableCell align="right">{formatINR(calcResult.post_tax_maturity)}</TableCell></TableRow>
                    <TableRow><TableCell>Inflation-adjusted</TableCell><TableCell align="right">{formatINR(calcResult.inflation_adjusted_maturity)}</TableCell></TableRow>
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
