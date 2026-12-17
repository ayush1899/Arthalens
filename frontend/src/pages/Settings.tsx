import { useState } from 'react';
import {
  Alert, Box, Button, Card, CardContent, FormControlLabel, Grid, MenuItem, Select, Stack,
  Switch, TextField, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import { useMeta } from '@/api/queries';
import { useUi } from '@/store/ui';
import { useAuth } from '@/store/auth';
import { api } from '@/api/client';

export default function Settings() {
  const meta = useMeta();
  const { mode, toggleMode } = useUi();
  const user = useAuth((s) => s.user);
  const [mfa, setMfa] = useState<{ secret: string; otpauth_url: string } | null>(null);
  const [code, setCode] = useState('');
  const [msg, setMsg] = useState('');
  const [suit, setSuit] = useState({ risk_tolerance: 'medium', investment_horizon: 'long', consent: false });

  const startMfa = async () => setMfa((await api.post('/auth/mfa/setup')).data);
  const confirmMfa = async () => {
    await api.post('/auth/mfa/confirm', { code });
    setMsg('MFA enabled.');
    setMfa(null);
  };
  const saveSuit = async () => {
    await api.put('/auth/suitability', suit);
    setMsg('Suitability profile saved. Note: personalised advice remains disabled pending compliance.');
  };
  const exportData = async () => {
    const data = (await api.get('/auth/export')).data;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'bma-account-export.json'; a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Box>
      <PageHeader title="Settings" subtitle={`Signed in as ${user?.email ?? ''}`} />
      {msg && <Alert severity="success" sx={{ mb: 2 }} onClose={() => setMsg('')}>{msg}</Alert>}
      <Grid container spacing={2}>
        <Grid item xs={12} md={6}>
          <Card variant="outlined" sx={{ mb: 2 }}>
            <CardContent>
              <Typography variant="h3" gutterBottom>Appearance</Typography>
              <FormControlLabel control={<Switch checked={mode === 'dark'} onChange={toggleMode} />} label="Dark mode" />
            </CardContent>
          </Card>

          <Card variant="outlined" sx={{ mb: 2 }}>
            <CardContent>
              <Typography variant="h3" gutterBottom>Two-factor authentication (TOTP)</Typography>
              {user?.mfa_enabled ? (
                <Alert severity="success">MFA is enabled on your account.</Alert>
              ) : mfa ? (
                <Stack spacing={1.5}>
                  <Typography variant="body2">Add this secret to your authenticator app:</Typography>
                  <TextField size="small" value={mfa.secret} InputProps={{ readOnly: true }} />
                  <TextField size="small" label="Enter 6-digit code" value={code} onChange={(e) => setCode(e.target.value)} />
                  <Button variant="contained" onClick={confirmMfa}>Confirm &amp; enable</Button>
                </Stack>
              ) : (
                <Button variant="outlined" onClick={startMfa}>Set up MFA</Button>
              )}
            </CardContent>
          </Card>

          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Your data</Typography>
              <Stack direction="row" spacing={1}>
                <Button variant="outlined" onClick={exportData}>Export my data</Button>
              </Stack>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
                Account deletion is available via API (DELETE /api/auth/account) and deactivates your account.
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Suitability profile</Typography>
              <Alert severity="warning" sx={{ mb: 2 }}>{meta.data?.disclaimers?.personalized_advice}</Alert>
              <Stack spacing={1.5}>
                <Select size="small" value={suit.risk_tolerance} onChange={(e) => setSuit({ ...suit, risk_tolerance: e.target.value })}>
                  {['low', 'medium', 'high'].map((v) => <MenuItem key={v} value={v}>Risk: {v}</MenuItem>)}
                </Select>
                <Select size="small" value={suit.investment_horizon} onChange={(e) => setSuit({ ...suit, investment_horizon: e.target.value })}>
                  {['short', 'medium', 'long'].map((v) => <MenuItem key={v} value={v}>Horizon: {v}</MenuItem>)}
                </Select>
                <FormControlLabel
                  control={<Switch checked={suit.consent} onChange={(e) => setSuit({ ...suit, consent: e.target.checked })} />}
                  label="I consent to storing this profile"
                />
                <Button variant="contained" onClick={saveSuit} disabled={!suit.consent}>Save profile</Button>
              </Stack>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
