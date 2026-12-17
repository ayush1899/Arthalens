import { Alert, Box, Card, CardContent, Grid, Typography } from '@mui/material';
import PageHeader from '@/components/PageHeader';
import { useMeta } from '@/api/queries';

const TOPICS = [
  { t: 'What a forecast probability means', b: 'A probability is not a promise. A 60% chance of an up move still fails ~40% of the time. Always read the probability definition and confidence limitations.' },
  { t: 'Why verification tiers matter', b: 'Tier-1 sources (exchange filings, SEBI, RBI) are primary. A story repeated by many outlets is not more true — only independent corroboration and primary documents raise confidence.' },
  { t: 'Risk before return', b: 'A higher FD rate from a weaker institution can be worse after accounting for safety, DICGC insurance limits and liquidity. Compare on total merit, not headline rate.' },
  { t: 'Diversification & concentration', b: 'Concentration risk measures how much of a portfolio sits in one holding. Spreading exposure reduces single-name risk but never eliminates market risk.' },
  { t: 'Paper trading first', b: 'Practise strategies with virtual money. Real-money execution requires explicit controls and is disabled by default here.' },
  { t: 'VaR limitations', b: 'Value at Risk estimates a loss threshold at a confidence level over a horizon. It is not a worst case and underestimates tail events.' },
];

export default function Learn() {
  const meta = useMeta();
  return (
    <Box>
      <PageHeader title="Learn" subtitle="Educational research concepts. This is not investment advice." />
      <Alert severity="info" sx={{ mb: 2 }}>{meta.data?.disclaimers?.general}</Alert>
      <Alert severity="warning" sx={{ mb: 2 }}>{meta.data?.disclaimers?.personalized_advice}</Alert>
      <Grid container spacing={2}>
        {TOPICS.map((topic) => (
          <Grid item xs={12} md={6} key={topic.t}>
            <Card variant="outlined" sx={{ height: '100%' }}>
              <CardContent>
                <Typography variant="h3" sx={{ fontSize: '1.1rem' }} gutterBottom>{topic.t}</Typography>
                <Typography variant="body2" color="text.secondary">{topic.b}</Typography>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}
