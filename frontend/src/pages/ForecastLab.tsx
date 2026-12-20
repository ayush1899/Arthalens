import { useState } from 'react';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Chip,
  CircularProgress, Grid, LinearProgress, MenuItem, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField,
  ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import RefreshIcon from '@mui/icons-material/Refresh';
import ResearchDesk from '@/components/ResearchDesk';
import PageHeader from '@/components/PageHeader';
import ProvenanceChip from '@/components/ProvenanceChip';
import {
  useDailyMarketReport,
  useEvaluateForecastOutcomes,
  useForecast,
  useGenerateDailyMarketReport,
  useForecastLearning,
  useLocalAiBrief,
  useLocalAiStatus,
  useResearchStatus,
  useHistoryCoverage,
  useOptions,
  useDocumentAnalysis,
} from '@/api/queries';
import type { ForecastLearningStatus, ForecastOutcomeEvaluation } from '@/api/types';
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
  const report = useDailyMarketReport();
  const generateReport = useGenerateDailyMarketReport();
  const learning = useForecastLearning();
  const evaluateOutcomes = useEvaluateForecastOutcomes();
  const localAi = useLocalAiStatus();
  const localAiBrief = useLocalAiBrief();
  const [expiry, setExpiry] = useState('');
  const options = useOptions(symbol, expiry);
  const history = useHistoryCoverage(symbol);
  const researchStatus = useResearchStatus();
  const documentAnalysis = useDocumentAnalysis();
  const [documentText, setDocumentText] = useState('');
  const [assetFilter, setAssetFilter] = useState('all');
  const [search, setSearch] = useState('');
  const filteredItems = (report.data?.items ?? []).filter((item) => {
    const matchesAsset = assetFilter === 'all' || item.asset_class === assetFilter;
    const matchesSearch = `${item.symbol} ${item.name} ${item.sector}`.toLowerCase().includes(search.toLowerCase());
    return matchesAsset && matchesSearch;
  });

  const sig = data ? SIGNAL_LABEL[data.signal] ?? SIGNAL_LABEL.neutral : null;
  const probs = data?.probabilities;

  return (
    <Box>
      <PageHeader
        title="Forecast Lab"
        subtitle="Next-session research, transparent probabilities and local AI analysis for Indian markets."
      />

      <ResearchDesk symbol={symbol} />
      <Box sx={{ mb: 2 }} aria-live="polite">
        {history.isLoading && <LinearProgress aria-label="Checking staged history" />}
        {history.isError && <Alert severity="warning">Historical coverage unavailable.</Alert>}
        {history.data && (
          <Alert severity={history.data.quarantined || !history.data.bars ? 'warning' : 'info'}>
            <strong>{history.data.symbol} · {history.data.mode} · Staged daily history</strong>
            <Typography variant="body2">
              {history.data.bars
                ? `${history.data.bars.toLocaleString('en-IN')} bars · ${history.data.first} to ${history.data.last}`
                : 'No daily bars captured yet'}
              {' · '}{history.data.quarantined} quarantined
              {history.data.captured && ` · Last addition ${formatIST(history.data.captured)}`}
            </Typography>
          </Alert>
        )}
      </Box>

      <Accordion sx={{ mb: 2 }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="h5">{symbol} · Upstox option chain</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <Stack direction="row" spacing={2} alignItems="center">
            <TextField type="date" label="Contract expiry" value={expiry}
              InputLabelProps={{ shrink: true }} onChange={(e) => setExpiry(e.target.value)} />
            <Button disabled={!expiry || options.isFetching} onClick={() => void options.refetch()}>
              {options.isFetching ? 'Loading…' : 'Fetch chain'}
            </Button>
          </Stack>
          {options.isError && <Alert severity="warning">
            Chain unavailable. Check the Upstox connection, instrument mapping and expiry.
          </Alert>}
          {!options.isError && options.data && <>
            <Typography sx={{ my: 2 }}>
              {options.data.underlying} · Retrieved {formatIST(options.data.retrieved)}
              {' · '}Put/call OI ratio {options.data.pcr?.toFixed(2) ?? 'unavailable'}
              {' · '}Quote freshness unverified
            </Typography>
            <Box sx={{ maxHeight: 380, overflow: 'auto' }}>
              <Table size="small" stickyHeader>
                <TableHead><TableRow>
                  {['Call OI', 'Change', 'IV', 'Volume', 'Spread', 'Strike', 'Put OI', 'Change', 'IV', 'Volume', 'Spread']
                    .map((label, i) => <TableCell align="right" key={i}>{label}</TableCell>)}
                </TableRow></TableHead>
                <TableBody>{options.data.strikes.map(({ strike, call, put }) => (
                  <TableRow key={strike} hover>
                    {[call.oi, call.change, call.iv, call.volume, call.spread, strike,
                      put.oi, put.change, put.iv, put.volume, put.spread].map((value, i) =>
                      <TableCell align="right" key={i} sx={{ fontWeight: i === 5 ? 700 : 400 }}>
                        {value?.toLocaleString('en-IN') ?? '—'}
                      </TableCell>)}
                  </TableRow>
                ))}</TableBody>
              </Table>
            </Box>
          </>}
        </AccordionDetails>
      </Accordion>

      <Card variant="outlined" sx={{ mb: 3, borderColor: 'primary.main' }}>
        <CardContent>
          <Stack direction={{ xs: 'column', md: 'row' }} justifyContent="space-between" spacing={2}>
            <Box>
              <Typography variant="h4">Forecast quality</Typography>
              <Typography color="text.secondary">
                Predictions are stored and scored against subsequent market closes. Review coverage and data source before relying on a result.
              </Typography>
            </Box>
            <Button
              variant="outlined"
              disabled={evaluateOutcomes.isPending}
              onClick={() => {
                evaluateOutcomes.mutate(undefined, {
                  onSuccess: () => {
                    learning.refetch();
                    report.refetch();
                  },
                });
              }}
            >
              {evaluateOutcomes.isPending ? 'Scoring outcomesâ€¦' : 'Score pending outcomes'}
            </Button>
          </Stack>

          {learning.isLoading && <LinearProgress sx={{ mt: 2 }} />}
          {learning.data && (
            <LearningDashboard learning={learning.data} evaluation={evaluateOutcomes.data} />
          )}
        </CardContent>
      </Card>

      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Stack direction={{ xs: 'column', md: 'row' }} justifyContent="space-between" spacing={2}>
            <Box>
              <Typography variant="h4">Private local AI</Typography>
              <Typography color="text.secondary">
                Ollama runs on this computer and explains the saved market report. Probabilities continue to come from the quantitative forecast pipeline.
              </Typography>
            </Box>
            <Button
              variant="outlined"
              disabled={localAiBrief.isPending || !localAi.data?.available}
              onClick={() => localAiBrief.mutate()}
            >
              {localAiBrief.isPending ? 'Generating locallyâ€¦' : 'Generate local AI brief'}
            </Button>
          </Stack>
          {localAi.data && (
            <Stack direction="row" spacing={1} sx={{ mt: 2 }} flexWrap="wrap" useFlexGap>
              <Chip
                size="small"
                color={localAi.data.available && localAi.data.model_available ? 'success' : 'warning'}
                label={
                  localAi.data.available && localAi.data.model_available
                    ? `Ollama ready Â· ${localAi.data.model}`
                    : `Ollama unavailable Â· ${localAi.data.model}`
                }
              />
              {localAi.data.base_url && (
                <Chip size="small" variant="outlined" label={localAi.data.base_url} />
              )}
            </Stack>
          )}
          {localAiBrief.data?.text && (
            <Alert severity={localAiBrief.data.available ? 'success' : 'warning'} sx={{ mt: 2 }}>
              {localAiBrief.data.text}
            </Alert>
          )}
        </CardContent>
      </Card>

      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h4" gutterBottom>Research models and data health</Typography>
          <Typography color="text.secondary" sx={{ mb: 2 }}>
            Live provider health and installed model availability. Optional time-series experiments stay out of production forecasts until validated.
          </Typography>
          {researchStatus.data && (
            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
              {Object.entries(researchStatus.data.research_models ?? {}).map(([name, info]: [string, any]) => (
                <Chip key={name} variant="outlined" color={info.installed ? 'success' : 'default'}
                  label={`${name.replace(/_/g, ' ')} Â· ${info.installed ? 'installed' : 'not installed'}`} />
              ))}
              {Object.entries(researchStatus.data.providers ?? {}).map(([name, info]: [string, any]) => (
                <Chip key={name} variant="outlined" color={info.healthy ? 'success' : 'warning'}
                  label={`${name}: ${info.provider} Â· ${info.healthy ? 'available' : 'unavailable'}`} />
              ))}
            </Stack>
          )}
          <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 1 }}>
            Broker historical and streaming access requires your own authorised account credentials. Sources can have separate reuse terms.
          </Typography>
        </CardContent>
      </Card>

      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h4" gutterBottom>Analyse a company filing locally</Typography>
          <Typography color="text.secondary" sx={{ mb: 2 }}>
            Paste text from a report or exchange filing. Ollama extracts cited facts and risks on this computer.
          </Typography>
          <Stack spacing={1.5}>
            <TextField multiline minRows={5} label="Filing or report text" value={documentText}
              onChange={(event) => setDocumentText(event.target.value)} inputProps={{ maxLength: 50000 }} />
            <Button variant="outlined" disabled={documentAnalysis.isPending || documentText.trim().length < 40}
              onClick={() => documentAnalysis.mutate({ text: documentText, source: 'User-provided document', symbol })}>
              {documentAnalysis.isPending ? 'Analysing locallyâ€¦' : 'Analyse document'}
            </Button>
            {documentAnalysis.data && <Alert severity={documentAnalysis.data.available ? 'info' : 'warning'}>
              <pre style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{JSON.stringify(documentAnalysis.data.analysis ?? documentAnalysis.data, null, 2)}</pre>
            </Alert>}
          </Stack>
        </CardContent>
      </Card>

      <Card variant="outlined" sx={{ mb: 3, overflow: 'visible' }}>
        <CardContent>
          <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" spacing={2} sx={{ mb: 2 }}>
            <Box>
              <Typography variant="h4">Next-session outlook</Typography>
              <Typography color="text.secondary">
                {report.data
                  ? `For ${report.data.forecast_for ?? 'the next trading session'} Â· generated ${formatIST(report.data.generated_at)} Â· refreshes daily at 10:00 PM IST`
                  : 'Daily forecast report, scheduled for 10:00 PM IST'}
              </Typography>
            </Box>
            <Button
              startIcon={<RefreshIcon />}
              onClick={() => report.refetch()}
              disabled={report.isFetching}
              variant="outlined"
            >
              Refresh report
            </Button>
            <Button
              variant="contained"
              onClick={() => generateReport.mutate()}
              disabled={generateReport.isPending}
            >
              {generateReport.isPending ? 'Generatingâ€¦' : 'Generate report now'}
            </Button>
          </Stack>

          {report.isLoading && <LinearProgress sx={{ mb: 2 }} />}
          {report.isError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              The daily market report could not be loaded. Please retry; no substitute forecast was generated.
            </Alert>
          )}

          {report.data && (
            <>
              <Grid container spacing={1.5} sx={{ mb: 2 }}>
                <Grid item xs={6} md={3}>
                  <SummaryCard label="Tracked assets" value={report.data.coverage.supported_assets} />
                </Grid>
                <Grid item xs={6} md={3}>
                  <SummaryCard label="Positive open scenarios" value={report.data.breadth.positive} tone="success" />
                </Grid>
                <Grid item xs={6} md={3}>
                  <SummaryCard label="Negative open scenarios" value={report.data.breadth.negative} tone="error" />
                </Grid>
                <Grid item xs={6} md={3}>
                  <SummaryCard label="Abstaining / flat" value={report.data.breadth.abstained_or_flat} />
                </Grid>
              </Grid>

              <Alert severity="info" sx={{ mb: 2 }}>
                {report.data.coverage.universe_note} Confidence (0â€“10) is a calibrated class probability, not a
                forecast success rate. Outcomes are uncertain; abstentions are intentional.
              </Alert>

              <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} sx={{ mb: 2 }}>
                <TextField
                  size="small"
                  label="Search asset"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  sx={{ minWidth: { md: 250 } }}
                />
                <TextField
                  select
                  size="small"
                  label="Asset class"
                  value={assetFilter}
                  onChange={(event) => setAssetFilter(event.target.value)}
                  sx={{ minWidth: 180 }}
                >
                  <MenuItem value="all">All tracked assets</MenuItem>
                  <MenuItem value="equity">Equities</MenuItem>
                  <MenuItem value="index">Indices</MenuItem>
                  <MenuItem value="metal">Gold & silver proxies</MenuItem>
                </TextField>
                <Box sx={{ flex: 1 }} />
                <Typography variant="caption" color="text.secondary" alignSelf="center">
                  Data mode: {report.data.data_mode} Â· {report.data.coverage.covered_equities} equities covered Â· USD metals are futures proxies.
                </Typography>
              </Stack>

              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Asset</TableCell>
                    <TableCell>Opening-gap view</TableCell>
                    <TableCell align="right">Confidence / 10</TableCell>
                    <TableCell align="right">Latest close</TableCell>
                    <TableCell>Data source</TableCell>
                    <TableCell />
                  </TableRow>
                </TableHead>
                <TableBody>
                  {filteredItems.map((item) => (
                    <TableRow key={`${item.asset_class}-${item.symbol}`} hover>
                      <TableCell>
                        <Typography fontWeight={700}>{item.symbol}</Typography>
                        <Typography variant="caption" color="text.secondary">{item.name}</Typography>
                      </TableCell>
                      <TableCell>
                        {item.abstained || !item.opening_outlook ? (
                          <Stack>
                            <Chip size="small" color="warning" label="Abstain â€” insufficient evidence" sx={{ width: 'fit-content' }} />
                            {item.abstain_reasons.length > 0 && (
                              <Typography variant="caption" color="text.secondary">
                                {item.abstain_reasons.map((reason) => reason.replace(/_/g, ' ')).join(', ')}
                              </Typography>
                            )}
                          </Stack>
                        ) : (
                          <Stack>
                            <Chip
                              size="small"
                              color={item.opening_outlook.direction === 'positive' ? 'success' : item.opening_outlook.direction === 'negative' ? 'error' : 'default'}
                              label={`${item.opening_outlook.direction} open`}
                              sx={{ width: 'fit-content' }}
                            />
                            {item.opening_outlook.probabilities && (
                              <Typography variant="caption" color="text.secondary">
                                +{(item.opening_outlook.probabilities.positive * 100).toFixed(0)}% Â· âˆ’{(item.opening_outlook.probabilities.negative * 100).toFixed(0)}% Â· flat {(item.opening_outlook.probabilities.flat * 100).toFixed(0)}%
                              </Typography>
                            )}
                          </Stack>
                        )}
                      </TableCell>
                      <TableCell align="right">
                        {item.opening_outlook?.confidence_score != null ? `${item.opening_outlook.confidence_score.toFixed(1)} / 10` : 'â€”'}
                      </TableCell>
                      <TableCell align="right">
                        {item.price == null ? 'â€”' : `${item.price.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${item.price_unit}`}
                        <Typography display="block" variant="caption" color="text.secondary">
                          {item.latest_bar_date ?? 'No price'}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {item.provenance && <ProvenanceChip provenance={item.provenance ?? undefined} />}
                        {item.provenance?.provider_name && (
                          <Typography display="block" variant="caption" color="text.secondary">
                            {item.provenance.provider_name}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell>
                        <Button size="small" onClick={() => { setInput(item.symbol); setSymbol(item.symbol); }}>
                          Inspect
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                  {filteredItems.length === 0 && (
                    <TableRow><TableCell colSpan={6}>No assets match these filters.</TableCell></TableRow>
                  )}
                </TableBody>
              </Table>
              <Typography display="block" variant="caption" color="text.secondary" sx={{ mt: 1 }}>
                {report.data.disclaimer}
              </Typography>
            </>
          )}
        </CardContent>
      </Card>

      <Typography variant="h4" sx={{ mb: 1 }}>Single-asset research</Typography>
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
                    <strong>Insufficient confidence â€” no actionable signal.</strong>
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
                  <Chip
                    size="small"
                    variant="outlined"
                    label={data.confidence_score == null ? 'confidence unavailable' : `confidence ${data.confidence_score.toFixed(1)} / 10`}
                    sx={{ mr: 1 }}
                  />
                  <ProvenanceChip provenance={data.provenance} />
                </Box>
                {data.market_regime && <Alert severity="info" sx={{ mt: 1 }}>
                  Regime: {data.market_regime.regime.replace(/_/g, ' ')} Â· indicative confidence {(data.market_regime.confidence * 100).toFixed(0)}%
                </Alert>}
                {data.model_ensemble && <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 1 }}>
                  Ensemble: {data.model_ensemble.models.join(', ')} Â· weights {Object.entries(data.model_ensemble.weights).map(([name, value]) => `${name} ${(Number(value) * 100).toFixed(0)}%`).join(' Â· ')}
                </Typography>}
                <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 1 }}>
                  Score is the top calibrated class probability Ã— 10; it is not the historical probability of being correct.
                </Typography>
                {data.opening_outlook && (
                  <Alert severity={data.opening_outlook.abstained ? 'warning' : 'info'} sx={{ mt: 1 }}>
                    Next-session opening gap: {data.opening_outlook.abstained
                      ? 'model abstained'
                      : `${data.opening_outlook.direction} Â· confidence ${data.opening_outlook.confidence_score?.toFixed(1) ?? 'â€”'} / 10`}
                  </Alert>
                )}
                <Typography variant="caption" display="block" sx={{ mt: 1 }}>
                  Generated {formatIST(data.created_at)} Â· expires {formatIST(data.expires_at)}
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

function LearningDashboard({ learning, evaluation }: { learning: ForecastLearningStatus; evaluation?: ForecastOutcomeEvaluation }) {
  const accuracy = learning.accuracy_percent ?? 0;
  return (
    <Box sx={{ mt: 2 }}>
      {evaluation && (
        <Alert severity="success" sx={{ mb: 2 }}>
          Outcome scoring completed. The dashboard reflects all newly evaluated predictions.
        </Alert>
      )}
      <Grid container spacing={1.5}>
        <Grid item xs={6} md={3}>
          <Card variant="outlined">
            <CardContent sx={{ textAlign: 'center', '&:last-child': { pb: 2 } }}>
              <Box sx={{ position: 'relative', display: 'inline-flex' }}>
                <CircularProgress
                  variant="determinate"
                  value={learning.accuracy_percent ?? 0}
                  size={86}
                  thickness={5}
                  color={accuracy >= 85 ? 'success' : accuracy >= 60 ? 'warning' : 'primary'}
                />
                <Box
                  sx={{
                    position: 'absolute',
                    inset: 0,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Typography variant="h5" fontWeight={800}>
                    {learning.accuracy_percent == null ? 'â€”' : `${learning.accuracy_percent.toFixed(1)}%`}
                  </Typography>
                </Box>
              </Box>
              <Typography variant="caption" color="text.secondary" display="block">Realised accuracy</Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={6} md={3}>
          <SummaryCard label="Scored predictions" value={learning.scored_predictions} />
        </Grid>
        <Grid item xs={6} md={3}>
          <SummaryCard label="Waiting for outcome" value={learning.pending_predictions} />
        </Grid>
        <Grid item xs={6} md={3}>
          <Card variant="outlined">
            <CardContent sx={{ '&:last-child': { pb: 2 } }}>
              <Typography variant="h4">{learning.learning_status === 'learning' ? 'ACTIVE' : 'WARMING'}</Typography>
              <Typography variant="caption" color="text.secondary">
                {learning.minimum_samples_for_blend} scored outcomes required for empirical blend
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Alert
        severity={learning.learning_status === 'learning' ? 'success' : 'info'}
        sx={{ mt: 2 }}
      >
        {learning.learning_method} Brier score: {learning.brier_score == null ? 'not yet available' : learning.brier_score.toFixed(4)}.
      </Alert>

      {learning.interval_coverage != null && (
        <Typography sx={{mt:2}}>Observed coverage of 90% intervals · {(learning.interval_coverage * 100).toFixed(1)}%
          {' across '}{learning.interval_observations} outcomes</Typography>
      )}
      {learning.calibration_bins.length > 0 && (
        <Card variant="outlined" sx={{ mt: 2 }}>
          <CardContent>
            <Typography variant="h4" gutterBottom>Calibration curve â€” predicted vs. realised</Typography>
            <Stack spacing={1}>
              {learning.calibration_bins.map((bin) => (
                <Grid container alignItems="center" key={bin.confidence_bucket} spacing={1}>
                  <Grid item xs={2} md={1}>
                    <Typography variant="caption">{bin.confidence_bucket}</Typography>
                  </Grid>
                  <Grid item xs={7} md={9}>
                    <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
                      <Box
                        sx={{
                          width: `${Math.max(2, bin.average_confidence * 100)}%`,
                          height: 8,
                          borderRadius: 4,
                          bgcolor: 'primary.main',
                        }}
                        title={`Predicted ${(bin.average_confidence * 100).toFixed(1)}%`}
                      />
                      <Box
                        sx={{
                          width: `${Math.max(2, bin.empirical_accuracy * 100)}%`,
                          height: 8,
                          borderRadius: 4,
                          bgcolor: 'success.main',
                        }}
                        title={`Realised ${(bin.empirical_accuracy * 100).toFixed(1)}%`}
                      />
                    </Box>
                  </Grid>
                  <Grid item xs={3} md={2}>
                    <Typography variant="caption" color="text.secondary">
                      n={bin.samples}
                    </Typography>
                  </Grid>
                </Grid>
              ))}
            </Stack>
          </CardContent>
        </Card>
      )}

      {learning.recent_outcomes.length > 0 && (
        <Table size="small" sx={{ mt: 2 }}>
          <TableHead>
            <TableRow>
              <TableCell>Prediction</TableCell>
              <TableCell>Predicted</TableCell>
              <TableCell>Actual</TableCell>
              <TableCell align="right">Return</TableCell>
              <TableCell align="right">Result</TableCell>
              <TableCell align="right">Evaluated</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {learning.recent_outcomes.map((outcome) => (
              <TableRow key={outcome.forecast_id}>
                <TableCell>{outcome.symbol} Â· {outcome.horizon}</TableCell>
                <TableCell>{outcome.predicted_signal.replace(/_/g, ' ')}</TableCell>
                <TableCell>{outcome.actual_direction}</TableCell>
                <TableCell align="right">{(outcome.realized_return * 100).toFixed(2)}%</TableCell>
                <TableCell align="right">
                  <Chip
                    size="small"
                    color={outcome.correct ? 'success' : 'error'}
                    label={outcome.correct ? 'Correct' : 'Incorrect'}
                  />
                </TableCell>
                <TableCell align="right">{formatIST(outcome.evaluated_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Box>
  );
}

function SummaryCard({ label, value, tone = 'default' }: { label: string; value: number; tone?: 'default' | 'success' | 'error' }) {
  const color = tone === 'success' ? 'success.main' : tone === 'error' ? 'error.main' : 'text.primary';
  return (
    <Card variant="outlined">
      <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
        <Typography variant="h4" color={color}>{value}</Typography>
        <Typography variant="caption" color="text.secondary">{label}</Typography>
      </CardContent>
    </Card>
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
