import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import { useAuth, type AuthUser } from '@/store/auth';
import type {
  DailyMarketReport,
  ForecastResponse,
  ForecastOutcomeEvaluation,
  LocalAiStatus,
  IndexDTO,
  Meta,
  NewsItem,
  QuoteDTO,
} from './types';

// ---------------- meta ----------------
export function useMeta() {
  return useQuery<Meta>({
    queryKey: ['meta'],
    queryFn: async () => (await api.get('/meta')).data,
    staleTime: 60_000,
  });
}

// ---------------- auth ----------------
export function useLogin() {
  const setAuth = useAuth((s) => s.setAuth);
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { email: string; password: string; totp?: string }) => {
      const resp = await api.post('/auth/login', vars);
      return resp.data as { access_token: string };
    },
    onSuccess: async (data) => {
      setAuth(data.access_token);
      const me = (await api.get('/auth/me')).data as AuthUser;
      useAuth.getState().setUser(me);
      qc.invalidateQueries();
    },
  });
}

export function useRegister() {
  return useMutation({
    mutationFn: async (vars: { email: string; password: string; full_name?: string }) =>
      (await api.post('/auth/register', vars)).data,
  });
}

export function useLogout() {
  const clear = useAuth((s) => s.clear);
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      try {
        await api.post('/auth/logout');
      } catch {
        /* ignore */
      }
    },
    onSuccess: () => {
      clear();
      qc.clear();
    },
  });
}

export function useBootstrapSession() {
  // On app load, try to restore a session via refresh cookie.
  const setAuth = useAuth((s) => s.setAuth);
  return useQuery({
    queryKey: ['bootstrap'],
    queryFn: async () => {
      try {
        const resp = await api.post('/auth/refresh');
        setAuth(resp.data.access_token);
        const me = (await api.get('/auth/me')).data as AuthUser;
        useAuth.getState().setUser(me);
        return me;
      } catch {
        return null;
      }
    },
    retry: false,
    staleTime: Infinity,
  });
}

// ---------------- market ----------------
export function useIndices() {
  return useQuery<IndexDTO[]>({
    queryKey: ['indices'],
    queryFn: async () => (await api.get('/market/indices')).data,
    refetchInterval: 30_000,
  });
}

export function useMarketStatus() {
  return useQuery({
    queryKey: ['market-status'],
    queryFn: async () => (await api.get('/market/status')).data,
    refetchInterval: 60_000,
  });
}

export function useMovers() {
  return useQuery({
    queryKey: ['movers'],
    queryFn: async () => (await api.get('/market/movers')).data,
    refetchInterval: 30_000,
  });
}

export function useHeatmap() {
  return useQuery({
    queryKey: ['heatmap'],
    queryFn: async () => (await api.get('/market/heatmap')).data,
    refetchInterval: 60_000,
  });
}

export function useBreadth() {
  return useQuery({
    queryKey: ['breadth'],
    queryFn: async () => (await api.get('/market/breadth')).data,
  });
}

export function useMacro() {
  return useQuery({
    queryKey: ['macro'],
    queryFn: async () => (await api.get('/market/macro')).data,
  });
}

// ---------------- stocks ----------------
export function useStockSearch(q: string) {
  return useQuery({
    queryKey: ['stock-search', q],
    queryFn: async () => (await api.get('/stocks/search', { params: { q } })).data,
  });
}

export function useStockDetail(symbol: string) {
  return useQuery({
    queryKey: ['stock', symbol],
    queryFn: async () => (await api.get(`/stocks/${symbol}`)).data,
    enabled: !!symbol,
  });
}

export function useStockHistory(symbol: string) {
  return useQuery({
    queryKey: ['stock-history', symbol],
    queryFn: async () => (await api.get(`/stocks/${symbol}/history`)).data,
    enabled: !!symbol,
  });
}

export function useStockFilings(symbol: string) {
  return useQuery({
    queryKey: ['stock-filings', symbol],
    queryFn: async () => (await api.get(`/stocks/${symbol}/filings`)).data,
    enabled: !!symbol,
  });
}

export function useQuote(symbol: string) {
  return useQuery<QuoteDTO>({
    queryKey: ['quote', symbol],
    queryFn: async () => (await api.get(`/market/quote/${symbol}`)).data,
    enabled: !!symbol,
  });
}

// ---------------- news ----------------
export function useNews(filters: Record<string, string | number | undefined>) {
  return useQuery({
    queryKey: ['news', filters],
    queryFn: async () => (await api.get('/news', { params: filters })).data as {
      count: number;
      items: NewsItem[];
      filters: Record<string, unknown>;
    },
  });
}

// ---------------- gold / fd / macro ----------------
export function useGold() {
  return useQuery({
    queryKey: ['gold'],
    queryFn: async () => (await api.get('/gold/overview')).data,
  });
}

export function useFd(params: Record<string, string | number | boolean>) {
  return useQuery({
    queryKey: ['fd', params],
    queryFn: async () => (await api.get('/fd/products', { params })).data,
  });
}

// ---------------- portfolio / watchlist / alerts ----------------
export function usePortfolios() {
  return useQuery({
    queryKey: ['portfolios'],
    queryFn: async () => (await api.get('/portfolios')).data,
  });
}

export function usePortfolio(id: string) {
  return useQuery({
    queryKey: ['portfolio', id],
    queryFn: async () => (await api.get(`/portfolios/${id}`)).data,
    enabled: !!id,
  });
}

export function useWatchlists() {
  return useQuery({
    queryKey: ['watchlists'],
    queryFn: async () => (await api.get('/watchlists')).data,
  });
}

export function useWatchlist(id: string) {
  return useQuery({
    queryKey: ['watchlist', id],
    queryFn: async () => (await api.get(`/watchlists/${id}`)).data,
    enabled: !!id,
  });
}

export function useAlerts() {
  return useQuery({
    queryKey: ['alerts'],
    queryFn: async () => (await api.get('/alerts')).data,
  });
}

// ---------------- paper ----------------
export function usePaperAccount() {
  return useQuery({
    queryKey: ['paper-account'],
    queryFn: async () => (await api.get('/paper/account')).data,
  });
}

export function usePaperOrders() {
  return useQuery({
    queryKey: ['paper-orders'],
    queryFn: async () => (await api.get('/paper/orders')).data,
  });
}

// ---------------- forecast ----------------
export function useForecast(symbol: string, horizon: string) {
  return useQuery<ForecastResponse>({
    queryKey: ['forecast', symbol, horizon],
    queryFn: async () =>
      (await api.get(`/forecast/${symbol}`, { params: { horizon } })).data,
    enabled: !!symbol,
  });
}

export function useResearchStatus() {
  return useQuery({
    queryKey: ['forecast', 'research-status'],
    queryFn: async () => (await api.get('/forecast/research-status')).data,
    staleTime: 60_000,
  });
}

export function useDocumentAnalysis() {
  return useMutation({
    mutationFn: async (input: { text: string; source: string; symbol?: string }) =>
      (await api.post('/forecast/document-analysis', input)).data,
  });
}

export function useDailyMarketReport() {
  return useQuery<DailyMarketReport>({
    queryKey: ['forecast', 'daily-report'],
    queryFn: async () => (await api.get('/forecast/daily-report')).data,
    staleTime: 5 * 60_000,
    refetchOnWindowFocus: false,
  });
}

export function useGenerateDailyMarketReport() {
  const qc = useQueryClient();
  return useMutation<DailyMarketReport>({
    mutationFn: async () => (await api.post('/forecast/daily-report/generate')).data,
    onSuccess: (report) => qc.setQueryData(['forecast', 'daily-report'], report),
  });
}

export function useForecastLearning(symbol?: string, horizon?: string) {
  return useQuery({
    queryKey: ['forecast', 'learning-status', symbol ?? 'ALL', horizon ?? 'ALL'],
    queryFn: async () =>
      (await api.get('/forecast/learning-status', { params: { symbol, horizon } })).data,
    refetchInterval: 60_000,
  });
}

export function useEvaluateForecastOutcomes() {
  return useMutation<ForecastOutcomeEvaluation>({
    mutationFn: async () =>
      (await api.post('/forecast/evaluate-outcomes')).data,
  });
}

export function useLocalAiStatus() {
  return useQuery<LocalAiStatus>({
    queryKey: ['forecast', 'local-ai-status'],
    queryFn: async () => (await api.get('/forecast/ai-status')).data,
    refetchInterval: 60_000,
  });
}

export function useLocalAiBrief() {
  return useMutation<LocalAiStatus>({
    mutationFn: async () =>
      (await api.post('/forecast/ai-brief')).data,
  });
}

export function useHistoryCoverage(symbol: string) {
  return useQuery<{
    symbol: string; mode: string; bars: number; quarantined: number;
    first: string | null; last: string | null; captured: string | null;
  }>({
    queryKey: ['history-coverage', symbol],
    queryFn: async () => (await api.get('/forecast/history-coverage', { params: { symbol } })).data,
    enabled: Boolean(symbol),
    refetchInterval: 60000,
  });
}

type OptionLeg = { oi: number | null; change: number | null; iv: number | null;
  volume: number | null; spread: number | null };

export function useOptions(symbol: string, expiry: string) {
  return useQuery<{
    pcr: number | null; retrieved: string; expiry: string; underlying: string;
    strikes: Array<{ strike: number; call: OptionLeg; put: OptionLeg }>;
  }>({
    queryKey: ['options', symbol, expiry],
    queryFn: async () => (await api.get('/forecast/options/' + encodeURIComponent(symbol),
      { params: { expiry } })).data,
    enabled: false, retry: false,
  });
}
