import { useState } from 'react';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Chip,
  Grid, LinearProgress, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField,
  ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import PageHeader from '@/components/PageHeader';
import ProvenanceChip from '@/components/ProvenanceChip';
import { useForecast } from '@/api/queries';
import { formatIST } from '@/lib/format';

const SIGNAL_LABEL: Record<string, { text: string; color: 'success' | 'error' | 'default' | 'warning' }> = {
  bullish_research_signal: { text: 'Bullish research signal', color: 'success' },
  bearish_research_signal: { text: 'Bearish research signal', color: 'error' },
  neutral: { text: 'Neutral', color: 'default' },
  insufficient_confidence: { text: 'Insufficient confidence', color: 'warning' },
};

export default function ForecastLab() {
  const [symbol, setSymbol] = useState('RELIANCE');
  const [input, setInput] = useState('RELIANCE');
  const [horizon, setHorizon] = useState('1d');
  const { data, isLoading, isError } = useForecast(symbol, horizon);

  const sig = data ? SIGNAL_LABEL[data.signal] ?? SIGNAL_LABEL.neutral : null;
  const probs = data?.probabilities;

  return (
    <Box>
      <PageHeader
        title="Forecast Lab"
        subtitle="Probabilistic, explainable research signals — never guaranteed outcomes or buy/sell instructions."
      />

      <Stack direction="row" spacing={2} sx={{ mb: 2 }}>
        <TextField size="small" label="Symbol" value={input} onChange={(e) => setInput(e.target.value.toUpperCase())} />
        <Button variant="contained" onClick={() => setSymbol(input)}>Run</Button>
        <ToggleButtonGroup size="small" exclusive value={horizon} onChange={(_, v) => v && setHorizon(v)}>
          <ToggleButton value="1d">Next session</ToggleButton>
          <ToggleButton value="5d">5 sessions</ToggleButton>
          <ToggleButton value="20d">20 sessions</ToggleButton>
        </ToggleButtonGroup>
      </Stack>

      {isLoading && <LinearProgress />}
      {isError && <Alert severity="error">Could not generate a forecast.</Alert>}

      {data && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={5}>
            <Card variant="outlined">
              <CardContent>
                <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}>
                  <Typography variant="h3">{data.symbol}</Typography>
                  {sig && <Chip label={sig.text} color={sig.color} />}
                  <Chip size="small" variant="outlined" label={data.horizon_label} />
                </Stack>

                {data.abstained ? (
                  <Alert severity="warning" sx={{ mb: 2 }}>
                    <strong>Insufficient confidence — no actionable signal.</strong>
                    <Box component="ul" sx={{ m: 0, pl: 2 }}>
                      {data.abstain_reasons?.map((r: string) => <li key={r}>{r.replace(/_/g, ' ')}</li>)}
                    </Box>
                  </Alert>
                ) : (
                  probs && (
                    <Table size="small" sx={{ mb: 1 }}>
                      <TableBody>
                        <TableRow><TableCell>Probability up</TableCell><TableCell align="right">{(probs.up * 100).toFixed(1)}%</TableCell></TableRow>
                        <TableRow><TableCell>Probability down</TableCell><TableCell align="right">{(probs.down * 100).toFixed(1)}%</TableCell></TableRow>
                        <TableRow><TableCell>Probability neutral</TableCell><TableCell align="right">{(probs.neutral * 100).toFixed(1)}%</TableCell></TableRow>
                      </TableBody>
                    </Table>
                  )
                )}

                {data.probability_definition && (
                  <Typography variant="caption" color="text.secondary">{data.probability_definition}</Typography>
                )}

                {data.scenarios && (
                  <Table size="small" sx={{ mt: 1 }}>
                    <TableHead><TableRow><TableCell>Scenario</TableCell><TableCell align="right">Expected return</TableCell></TableRow></TableHead>
                    <TableBody>
                      <TableRow><TableCell>Bull</TableCell><TableCell align="right">{(data.scenarios.bull * 100).toFixed(2)}%</TableCell></TableRow>
                      <TableRow><TableCell>Base</TableCell><TableCell align="right">{(data.scenarios.base * 100).toFixed(2)}%</TableCell></TableRow>
                      <TableRow><TableCell>Bear</TableCell><TableCell align="right">{(data.scenarios.bear * 100).toFixed(2)}%</TableCell></TableRow>
                    </TableBody>
                  </Table>
                )}

                <Box sx={{ mt: 2 }}>
                  <Chip size="small" variant="outlined" label={`model ${data.model_version}`} sx={{ mr: 1 }} />
                  <Chip size="small" variant="outlined" label={`confidence ${((data.model_confidence ?? 0) * 100).toFixed(0)}%`} sx={{ mr: 1 }} />
                  <ProvenanceChip provenance={data.provenance} />
                </Box>
                <Typography variant="caption" display="block" sx={{ mt: 1 }}>
                  Generated {formatIST(data.created_at)} · expires {formatIST(data.expires_at)}
                </Typography>

                <Alert severity="info" sx={{ mt: 2 }}>{data.disclaimer}</Alert>
              </CardContent>
            </Card>
          </Grid>

          <Grid item xs={12} md={7}>
            <Card variant="outlined">
              <CardContent>
                <Typography variant="h3" gutterBottom>Why am I seeing this?</Typography>

                {data.explanation && (
                  <>
                    <Accordion defaultExpanded>
                      <AccordionSummary expandIcon={<ExpandMoreIcon />}>Contributing factors</AccordionSummary>
                      <AccordionDetails>
                        <Typography variant="subtitle2">Primary positive factors</Typography>
                        {data.explanation.primary_positive_factors?.map((f: any) => (
                          <Chip key={f.feature} size="small" label={`${f.feature} (+${f.contribution})`} sx={{ mr: 0.5, mb: 0.5 }} />
                        ))}
                        <Typography variant="subtitle2" sx={{ mt: 1 }}>Primary negative factors</Typography>
                        {data.explanation.primary_negative_factors?.map((f: any) => (
                          <Chip key={f.feature} size="small" label={`${f.feature} (${f.contribution})`} sx={{ mr: 0.5, mb: 0.5 }} />
                        ))}
                        <Alert severity="info" sx={{ mt: 1 }}>{data.explanation.confidence_limitations}</Alert>
                      </AccordionDetails>
                    </Accordion>

                    <Accordion>
                      <AccordionSummary expandIcon={<ExpandMoreIcon />}>Out-of-sample performance vs baselines</AccordionSummary>
                      <AccordionDetails>
                        <BaselineTable wf={data.out_of_sample_performance} />
                      </AccordionDetails>
                    </Accordion>

                    <Accordion>
                      <AccordionSummary expandIcon={<ExpandMoreIcon />}>What would invalidate this</AccordionSummary>
                      <AccordionDetails>
                        <Box component="ul" sx={{ m: 0, pl: 2 }}>
                          {data.invalidation_conditions?.map((c: string) => <li key={c}>{c}</li>)}
                        </Box>
                        <Typography variant="caption" color="text.secondary">
                          AI usage: {data.explanation.ai_usage}
                        </Typography>
                      </AccordionDetails>
                    </Accordion>
                  </>
                )}
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}
    </Box>
  );
}

function BaselineTable({ wf }: { wf: any }) {
  if (!wf || wf.status !== 'ok') return <Typography color="text.secondary">Insufficient out-of-sample data.</Typography>;
  const rows: [string, any][] = [['model', wf.model], ...Object.entries(wf.baselines)];
  return (
    <Table size="small">
      <TableHead>
        <TableRow><TableCell>Method</TableCell><TableCell align="right">Log loss</TableCell><TableCell align="right">Brier</TableCell><TableCell align="right">Dir. acc.</TableCell></TableRow>
      </TableHead>
      <TableBody>
        {rows.map(([name, m]) => (
          <TableRow key={name}>
            <TableCell>{name.replace(/_/g, ' ')}</TableCell>
            <TableCell align="right">{m.log_loss}</TableCell>
            <TableCell align="right">{m.brier}</TableCell>
            <TableCell align="right">{m.directional_accuracy}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
