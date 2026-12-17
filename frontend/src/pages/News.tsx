import { useState } from 'react';
import {
  Box, Card, CardContent, Chip, FormControl, Grid, InputLabel, Link, MenuItem,
  Select, Skeleton, Stack, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import ProvenanceChip from '@/components/ProvenanceChip';
import { useNews } from '@/api/queries';
import { relativeTimeIST } from '@/lib/format';
import type { NewsItem } from '@/api/types';

const VERIFY_COLOR: Record<string, 'success' | 'info' | 'warning' | 'error' | 'default'> = {
  officially_confirmed: 'success',
  corroborated: 'info',
  single_source: 'warning',
  unverified: 'default',
  disputed: 'error',
  corrected: 'warning',
  retracted: 'error',
};

const TIER_LABEL: Record<number, string> = { 1: 'Tier 1 · Primary', 2: 'Tier 2', 3: 'Tier 3' };

export default function News() {
  const [tier, setTier] = useState('');
  const [verification, setVerification] = useState('');
  const [impact, setImpact] = useState('');
  const [category, setCategory] = useState('');

  const { data, isLoading } = useNews({
    tier: tier || undefined,
    verification_status: verification || undefined,
    impact: impact || undefined,
    event_category: category || undefined,
  });

  return (
    <Box>
      <PageHeader
        title="Verified News"
        subtitle="Evidence-oriented feed. Confidence reflects source tier and primary documents — not sentiment or copy count."
      />

      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2, flexWrap: 'wrap' }}>
        <FilterSelect label="Source tier" value={tier} setValue={setTier}
          options={[['', 'All'], ['1', 'Tier 1'], ['2', 'Tier 2'], ['3', 'Tier 3']]} />
        <FilterSelect label="Verification" value={verification} setValue={setVerification}
          options={[['', 'All'], ['officially_confirmed', 'Officially confirmed'],
            ['corroborated', 'Corroborated'], ['single_source', 'Single source'],
            ['unverified', 'Unverified'], ['disputed', 'Disputed']]} />
        <FilterSelect label="Impact" value={impact} setValue={setImpact}
          options={[['', 'All'], ['positive', 'Positive'], ['neutral', 'Neutral'], ['negative', 'Negative']]} />
        <FilterSelect label="Event" value={category} setValue={setCategory}
          options={[['', 'All'], ['results', 'Results'], ['merger', 'M&A'], ['regulatory', 'Regulatory'],
            ['dividend', 'Dividend'], ['litigation', 'Litigation']]} />
      </Stack>

      {isLoading ? (
        <Skeleton height={300} />
      ) : (
        <Grid container spacing={2}>
          {data?.items?.map((item: NewsItem) => (
            <Grid item xs={12} key={item.id}>
              <Card variant="outlined">
                <CardContent>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2, flexWrap: 'wrap' }}>
                    <Typography variant="h3" sx={{ fontSize: '1.05rem' }}>{item.headline}</Typography>
                    <Chip
                      size="small"
                      label={item.verification_status.replace(/_/g, ' ')}
                      color={VERIFY_COLOR[item.verification_status] ?? 'default'}
                    />
                  </Box>
                  <Typography variant="body2" color="text.secondary" sx={{ my: 1 }}>
                    {item.neutral_summary}
                  </Typography>
                  <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
                    <Chip size="small" variant="outlined" label={TIER_LABEL[item.publisher_tier]} />
                    <Chip size="small" variant="outlined" label={item.publisher} />
                    <Chip size="small" variant="outlined" label={`confidence ${(item.confidence * 100).toFixed(0)}%`} />
                    <Chip size="small" variant="outlined" label={`materiality ${(item.materiality * 100).toFixed(0)}%`} />
                    <Chip size="small" variant="outlined" label={item.event_category} />
                    <ProvenanceChip provenance={item.provenance} />
                    <Typography variant="caption" color="text.secondary">
                      {relativeTimeIST(item.published_at)}
                    </Typography>
                    <Link href={item.url} target="_blank" rel="noopener noreferrer" variant="caption">
                      source (demo link)
                    </Link>
                  </Stack>
                </CardContent>
              </Card>
            </Grid>
          ))}
          {data?.items?.length === 0 && <Grid item xs={12}><Typography>No news matches these filters.</Typography></Grid>}
        </Grid>
      )}
    </Box>
  );
}

function FilterSelect({
  label, value, setValue, options,
}: { label: string; value: string; setValue: (v: string) => void; options: [string, string][] }) {
  return (
    <FormControl size="small" sx={{ minWidth: 160 }}>
      <InputLabel>{label}</InputLabel>
      <Select label={label} value={value} onChange={(e) => setValue(e.target.value)}>
        {options.map(([v, l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}
      </Select>
    </FormControl>
  );
}
