import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip,
  LinearProgress, Stack, Tab, Tabs, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { api } from '@/api/client';
import { useAuth } from '@/store/auth';

type Hit = {source: string; page: number; quote: string; published_at: string};
type Evidence = {answer: string; citations: Hit[]; method: string};
type Event = {metric: string; value: number; unit: string; effective: string; published: string; source: string};
type Run = {id: string; state: string; error?: string; metrics?: {
  sessions: number; mean_ic: number; max_drawdown: number; net_return: number; passed: boolean;
  test_start: string; test_end: string;
}};
type Versions = {mode: string; champion: string | null; jobs: Run[];
  audit: Array<{target: string; at: number; action: string}>};
type Scores = {date: string; version: string; drift: boolean; stale: boolean; abstained: boolean;
  rankings: Array<{symbol: string; score: number}>};

function failure(error: unknown) {
  const message = (error as {response?: {data?: {detail?: string}}})?.response?.data?.detail;
  return typeof message === 'string' ? message : 'Request failed. Check service availability and inputs.';
}

function Filings({symbol}: {symbol: string}) {
  const [file, setFile] = useState<File>();
  const [source, setSource] = useState('');
  const [published, setPublished] = useState('');
  const [question, setQuestion] = useState('');
  const [asOf, setAsOf] = useState('');
  const [headline,setHeadline] = useState('');
  const sentiment = useMutation({
    mutationFn: async (text: string):Promise<{status: string; model?:string; scores?:Record<string,number>; reason?:string}> =>
      (await api.post('/research-docs/sentiment',{text})).data,
  });
  const ingest = useMutation({mutationFn: async () => {
    const body = new FormData();
    body.append('file', file!);
    body.append('symbol', symbol);
    body.append('source', source);
    body.append('published_at', new Date(published).toISOString());
    await api.post('/research-docs/ingest', body, {headers: {'Content-Type': 'multipart/form-data'}});
  }});
  const search = useMutation({mutationFn: async (generate: boolean): Promise<Evidence> =>
    (await api.post('/research-docs/search', {query: question, symbol, generate,
      as_of: asOf ? new Date(asOf).toISOString() : undefined})).data});
  return <Stack spacing={2}>
    <TextField multiline label="Hindi financial headline" value={headline}
      onChange={e=>{setHeadline(e.target.value);sentiment.reset();}} />
    <Button disabled={!headline.trim() || sentiment.isPending} onClick={()=>sentiment.mutate(headline)}>
      Analyse headline locally
    </Button>
    {headline && sentiment.variables===headline && sentiment.data && <Typography>
      {sentiment.data.reason ?? (sentiment.data.model+' · '+ Object.entries(sentiment.data.scores ?? {}).map(
        ([label,value])=>label+' '+(100*value).toFixed(1)+'%').join(' · '))}
    </Typography>}
    {headline && sentiment.variables===headline && sentiment.error && <Alert severity="warning">{failure(sentiment.error)}</Alert>}
    <Typography>Private records for {symbol}. Enter times in your browser’s local time zone.</Typography>
    <Stack direction={{xs:'column', md:'row'}} gap={2}>
      <Button component="label" variant="outlined">{file?.name ?? 'Choose filing'}
        <input type="file" hidden onChange={e => {setFile(e.target.files?.[0]); ingest.reset();}} />
      </Button>
      <TextField label="Source reference" value={source} onChange={e => setSource(e.target.value)} />
      <TextField type="datetime-local" label="Publication time" InputLabelProps={{shrink:true}}
        value={published} onChange={e => setPublished(e.target.value)} />
      <Button disabled={!file || !source.trim() || !published || ingest.isPending}
        onClick={() => ingest.mutate()}>Index filing</Button>
    </Stack>
    {ingest.isSuccess && <Alert severity="success">Filing indexed for {symbol}.</Alert>}
    {ingest.error && <Alert severity="warning">{failure(ingest.error)}</Alert>}
    <Stack direction={{xs:'column',md:'row'}} gap={2}>
      <TextField fullWidth label="Search your filings" value={question}
        onChange={e => {setQuestion(e.target.value); search.reset();}} />
      <TextField type="datetime-local" label="Available by" InputLabelProps={{shrink:true}}
        value={asOf} onChange={e => {setAsOf(e.target.value); search.reset();}} />
    </Stack>
    <Stack direction="row" gap={1}>
      <Button disabled={!question.trim() || search.isPending} onClick={() => search.mutate(false)}>Find passages</Button>
      <Button disabled={!question.trim() || search.isPending} onClick={() => search.mutate(true)}>Ask local AI</Button>
    </Stack>
    {(ingest.isPending || search.isPending) && <LinearProgress />}
    {search.error && <Alert severity="warning">{failure(search.error)}</Alert>}
    {search.data && <Box>
      <Typography>{search.data.answer}</Typography>
      <Typography variant="caption">{search.data.method}</Typography>
      {search.data.citations.map((hit,i) => <Box key={i} sx={{mt:2,pl:2,borderLeft:2,borderColor:'divider'}}>
        <Typography>{hit.quote}</Typography>
        <Button size="small" disabled={sentiment.isPending} onClick={()=>sentiment.mutate(hit.quote)}>
          Analyse sentiment
        </Button>
        {sentiment.variables===hit.quote && sentiment.data && <Typography variant="body2">
          {sentiment.data.reason ?? Object.entries(sentiment.data.scores ?? {}).map(([label,value]) =>
            label+' '+(100*value).toFixed(1)+'%').join(' · ')}
        </Typography>}
        {sentiment.variables===hit.quote && sentiment.error && <Alert severity="warning">{failure(sentiment.error)}</Alert>}
        <Typography variant="caption">{hit.source} · page {hit.page} · {hit.published_at}</Typography>
      </Box>)}
    </Box>}
  </Stack>;
}

type Reference = {source:string; symbol:string; rows:Array<{date:string;close:number}>;
  warning?:string; next_end_date?:string; actions:Array<{date:string;purpose:string}>};

function ReferenceHistory({symbol}:{symbol:string}) {
  const [kind,setKind] = useState('equity');
  const [id,setId] = useState(symbol);
  const [end,setEnd] = useState('');
  const query = useMutation({mutationFn:async (until:string):Promise<Reference> =>
    (await api.get('/intelligence/reference',{params:{kind,symbol:id.trim(),end:until || undefined}})).data});
  const page=query.data;
  return <Accordion><AccordionSummary expandIcon={<ExpandMoreIcon />}>Public history · separate from training</AccordionSummary>
    <AccordionDetails><Stack spacing={1}>
      <Typography variant="body2">External lookup for non-commercial information only. NSE prices are unadjusted.
        This sends the identifier and requested period to the provider.</Typography>
      <Tabs value={kind} onChange={(_,v)=>{setKind(v);setId(v==='nav'?'125497':v==='index'?'Nifty 50':symbol);query.reset();}}>
        <Tab label="NSE stock" value="equity"/><Tab label="NSE index" value="index"/><Tab label="Fund NAV" value="nav"/>
      </Tabs>
      <TextField label="Symbol, index name or scheme code" value={id} onChange={e=>{setId(e.target.value);query.reset();}}/>
      <TextField type="date" label="Through" InputLabelProps={{shrink:true}} value={end} onChange={e=>{setEnd(e.target.value);query.reset();}}/>
      <Button disabled={!id.trim() || query.isPending} onClick={()=>query.mutate(end)}>Fetch public history</Button>
      {query.isPending && <LinearProgress/>}
      {query.error && <Alert severity="warning">{failure(query.error)}</Alert>}
      {page && <>
        <Typography>{page.source} · {page.symbol} · {page.rows.length} observations since {page.rows[0].date}</Typography>
        {page.warning && <Alert severity="info">{page.warning}</Alert>}
        {page.actions.map((a,i)=><Typography key={i}>{a.date} · {a.purpose}</Typography>)}
        <Box component="pre" sx={{maxHeight:220,overflow:'auto'}}>{[...page.rows].reverse().map(
          r=>r.date+'    '+r.close.toLocaleString('en-IN',{maximumFractionDigits:5})).join('\n')}</Box>
        {page.next_end_date && <Button onClick={()=>query.mutate(page.next_end_date!)}>Earlier observations</Button>}
      </>}
    </Stack></AccordionDetails></Accordion>;
}

function Intelligence({symbol}: {symbol: string}) {
  const [asOf,setAsOf] = useState('');
  const result = useQuery({
    queryKey:['intelligence',symbol,asOf],
    queryFn: async (): Promise<Record<string, unknown>> => (await api.get('/intelligence/snapshot',
      {params:{symbol,as_of:asOf ? new Date(asOf).toISOString() : undefined}})).data,
  });
  const groups = Object.entries(result.data ?? {}).filter(([,v]) => Array.isArray(v) && v.length);
  return <Stack spacing={2}>
    <ReferenceHistory key={symbol} symbol={symbol}/>
    <TextField label="Known by (local time)" type="datetime-local" InputLabelProps={{shrink:true}}
      value={asOf} onChange={e => setAsOf(e.target.value)} />
    {result.isFetching && <LinearProgress />}
    {result.error && <Alert severity="warning">{failure(result.error)}</Alert>}
    {result.data && !groups.length && <Alert severity="info">No published observations available for this date.</Alert>}
    {groups.map(([key,rows]) => <Box key={key}>
      <Typography variant="h6" sx={{textTransform:'capitalize'}}>{key}</Typography>
      <Box sx={{maxHeight:300,overflow:'auto'}}>
        {(rows as Event[]).map((r,i) => <Box key={i} sx={{py:1,borderBottom:1,borderColor:'divider'}}>
          <Typography>{r.metric} · {r.value?.toLocaleString('en-IN')} {r.unit}</Typography>
          <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Effective {r.effective} · Published {r.published} · {r.source}</Typography>
        </Box>)}
      </Box>
    </Box>)}
  </Stack>;
}

type Diagnostic = Record<string, number | string | boolean>;
type Benchmark = { status?: string; data_provenance?: { mode: string; provider_name: string };
  optional_models?: { split?: string; status: string; training_rows?: number; test_rows?: number;
    models?: Record<string, Diagnostic> } };

function Experiments({symbol}: {symbol: string}) {
  const benchmark = useMutation({
    mutationFn: async (horizon: string):Promise<Benchmark> =>
      (await api.get('/forecast/research-benchmarks/' + encodeURIComponent(symbol), {params:{horizon}})).data,
  });
  const result = benchmark.data?.optional_models;
  const source = benchmark.data?.data_provenance;
  return <Stack spacing={2}>
    <Typography>Train and evaluate research models on {symbol}. This can take several minutes on CPU.</Typography>
    <Stack direction="row" gap={1}>
      {['1d','5d','20d'].map(h => <Button key={h} disabled={benchmark.isPending}
        onClick={()=>benchmark.mutate(h)}>Evaluate {h}</Button>)}
    </Stack>
    {benchmark.isPending && <LinearProgress />}
    {benchmark.error && <Alert severity="error">{failure(benchmark.error)}</Alert>}
    {benchmark.data && !result?.models && <Alert severity="warning">Insufficient history for evaluation.</Alert>}
    {result?.models && <>
      <Alert severity="info">{source?.mode} · {source?.provider_name} · {benchmark.variables} · {result.split}
        {' · '}{result.training_rows} training rows · {result.test_rows} test rows. Research only.</Alert>
      {Object.entries(result.models).map(([name, info]) => <Box key={name}>
        <Typography variant="h6">{name.replace(/_/g,' ')} · {info.status}</Typography>
        {Object.entries(info).filter(([k,v]) => k!=='status' && typeof v!=='object').map(([k,v]) =>
          <Typography variant="body2" key={k}>{k.replace(/_/g,' ')} {typeof v==='number'?Number(v.toFixed(5)):String(v)}</Typography>)}
      </Box>)}
    </>}
  </Stack>;
}

function Rankings() {
  const analyst = useAuth(s => s.isAnalyst());
  const admin = useAuth(s => s.isAdmin());
  const [symbols,setSymbols] = useState('RELIANCE, INFY, TCS');
  const [trials,setTrials] = useState(0);
  const status = useQuery({queryKey:['ranking-status'],
    queryFn:async ():Promise<Versions> => (await api.get('/rankings')).data,
    refetchInterval: query => query.state.data?.jobs.some(j => ['queued','running'].includes(j.state)) ? 4000 : false});
  const scores = useMutation({mutationFn:async (version:string):Promise<Scores> =>
    (await api.get('/rankings/scores',{params:{version}})).data});
  const action = useMutation({mutationFn: async (path:string) => {
    await api.post('/rankings'+path, path ? undefined : {symbols:symbols.split(','),trials});
  }, onSuccess:() => {scores.reset(); void status.refetch();}});
  return <Stack spacing={2}>
    <Typography>Next-session open to close · 20 bps assumed round-trip cost · {status.data?.mode}</Typography>
    {analyst && <Stack direction={{xs:'column',md:'row'}} gap={1}>
      <TextField fullWidth label="Aligned NSE symbols" value={symbols} onChange={e=>setSymbols(e.target.value)} />
      <TextField label="Optuna trials" type="number" inputProps={{min:0,max:50}}
        value={trials} onChange={e=>setTrials(Number(e.target.value))} />
      <Button disabled={action.isPending} onClick={()=>action.mutate('')}>Train candidate</Button>
    </Stack>}
    {(status.isLoading || action.isPending || scores.isPending) && <LinearProgress />}
    {[status.error, action.error, scores.error].map((err,i) => err && <Alert key={i} severity="warning">{failure(err)}</Alert>)}
    {status.data && !status.data.jobs.length && <Alert severity="info">No ranking experiments recorded in this mode.</Alert>}
    {status.data?.jobs.map(job => <Box key={job.id}>
      <Chip size="small" label={status.data?.champion===job.id?'Champion':job.state} /> {job.id.slice(0,8)} {job.error}
      {job.metrics && <>
        <Typography variant="body2">{job.metrics.test_start} to {job.metrics.test_end} · {job.metrics.sessions} sessions ·
          Mean rank IC {job.metrics.mean_ic.toFixed(3)} · Net return {(100*job.metrics.net_return).toFixed(2)}% ·
          Drawdown {(100*job.metrics.max_drawdown).toFixed(2)}%</Typography>
        <Button onClick={()=>scores.mutate(job.id)}>Inspect scores</Button>
        {admin && job.metrics.passed && status.data?.mode !== 'DEMO' && status.data?.champion!==job.id &&
          <Button disabled={action.isPending} onClick={()=>action.mutate('/'+job.id+'/promote')}>Promote reviewed candidate</Button>}
      </>}
    </Box>)}
    {scores.data && <Box>
      <Alert severity={scores.data.abstained?'warning':'info'}>{scores.data.date} · {scores.data.version.slice(0,8)} ·
        {scores.data.abstained?' Research only':' Active ranking'} {scores.data.drift?'· Drift detected':''}
        {scores.data.stale?'· Stale':''}</Alert>
      {scores.data.rankings.map((r,i)=><Typography key={r.symbol}>{i+1}. {r.symbol} · {r.score.toFixed(4)}</Typography>)}
    </Box>}
    {status.data?.audit.map((a,i)=><Box key={i}>{new Date(a.at*1000).toLocaleString()} · {a.action} · {a.target.slice(0,8)}
      {admin && a.target!==status.data?.champion &&
        <Button disabled={action.isPending} onClick={()=>action.mutate('/'+a.target+'/rollback')}>Restore version</Button>}
    </Box>)}
  </Stack>;
}

type OpenRun = {
  source:string; frequency:string; first:string; last:string; observations:number; url:string; terms:string;
  retrieved:string; test_rows:number; first_test_origin:string; last_test_target:string;
  metrics:Record<string,{accuracy:number; brier:number; log_loss:number}>;
  audit:{xgb_brier_wins:number}; research:{models:Record<string,{status:string}>};
};

function OpenResearch() {
  const result=useQuery({queryKey:['open-research'],queryFn:async ():Promise<Record<string,OpenRun>> =>
    (await api.get('/intelligence/open-research')).data});
  return <Stack spacing={2}>
    <Alert severity="info">Historical research across India. Each model predicts whether the next observation
      will be higher. These series are separate from the selected stock. Revised data may differ from original releases.</Alert>
    {result.isLoading && <LinearProgress/>}
    {result.error && <Alert severity="warning">{failure(result.error)}</Alert>}
    {result.data && !Object.keys(result.data).length && <Typography>No audited training run available.</Typography>}
    {Object.values(result.data ?? {}).map(r=><Box key={r.source}>
      <Typography variant="h6">{r.source}</Typography>
      <Typography>{r.observations.toLocaleString('en-IN')} observations · {r.frequency} · {r.first} to {r.last}</Typography>
      <Typography>Holdout of {r.test_rows} predictions · first forecast origin {r.first_test_origin} · last target {r.last_test_target}</Typography>
      <Box sx={{overflowX:'auto','& td, & th':{p:1,textAlign:'right'},'& td:first-of-type':{textAlign:'left'}}}>
        <table><thead><tr><th>Model</th><th>Accuracy</th><th>Brier score</th><th>Log loss</th></tr></thead>
        <tbody>{Object.entries(r.metrics).map(([name,m])=><tr key={name}><td>{name.replaceAll('_',' ')}</td>
          <td>{(100*m.accuracy).toFixed(2)}%</td><td>{m.brier.toFixed(4)}</td><td>{m.log_loss.toFixed(4)}</td></tr>)}</tbody></table>
      </Box>
      <Typography>Lower Brier score and log loss are better. With expanding training windows, XGBoost beat
        the training base rate on Brier score in {r.audit.xgb_brier_wins} of 5 periods.</Typography>
      <Typography variant="body2">Additional experiments completed · {Object.entries(r.research.models)
        .filter(([,m])=>m.status==='evaluated').map(([k])=>k.replaceAll('_',' ')).join(', ')}</Typography>
      <Button href={r.url} target="_blank" rel="noopener noreferrer">Source accessed {r.retrieved.slice(0,10)}</Button>
      <Button href={r.terms} target="_blank" rel="noopener noreferrer">Reuse terms</Button>
    </Box>)}
  </Stack>;
}

export default function ResearchDesk({symbol}: {symbol: string}) {
  const [tab,setTab] = useState(0);
  const [open,setOpen] = useState(false);
  return <Accordion expanded={open} onChange={(_,next)=>setOpen(next)} sx={{mb:2}}>
    <AccordionSummary expandIcon={<ExpandMoreIcon />}><Typography variant="h5">Research desk · {symbol}</Typography></AccordionSummary>
    <AccordionDetails>
      <Tabs value={tab} onChange={(_,v)=>setTab(v)} variant="scrollable" sx={{mb:3}}>
        <Tab label="Published data"/><Tab label="Private filings"/><Tab label="Stock rankings"/><Tab label="Model experiments"/><Tab label="Open data results"/>
      </Tabs>
      {open && (tab===0?<Intelligence symbol={symbol}/>:tab===1?<Filings key={symbol} symbol={symbol}/>:tab===2?<Rankings/>:tab===4?<OpenResearch/>:<Experiments key={symbol} symbol={symbol}/>)}
    </AccordionDetails>
  </Accordion>;
}
