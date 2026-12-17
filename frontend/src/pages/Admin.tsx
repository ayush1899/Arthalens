import { useEffect, useState } from 'react';
import {
  Box, Card, CardContent, Chip, Grid, Switch, Table, TableBody, TableCell, TableHead,
  TableRow, Typography,
} from '@mui/material';
import PageHeader from '@/components/PageHeader';
import { api } from '@/api/client';

export default function Admin() {
  const [providers, setProviders] = useState<Record<string, any>>({});
  const [runs, setRuns] = useState<any[]>([]);
  const [flags, setFlags] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);

  const load = async () => {
    const [p, r, f, u, a] = await Promise.all([
      api.get('/admin/providers'),
      api.get('/admin/ingestion-runs'),
      api.get('/admin/feature-flags'),
      api.get('/admin/users'),
      api.get('/admin/audit-logs'),
    ]);
    setProviders(p.data); setRuns(r.data); setFlags(f.data); setUsers(u.data); setAudit(a.data);
  };
  useEffect(() => { load(); }, []);

  const toggleFlag = async (key: string, enabled: boolean) => {
    await api.put(`/admin/feature-flags/${key}`, { enabled });
    load();
  };

  return (
    <Box>
      <PageHeader title="Admin Console" subtitle="Provider health, ingestion, feature flags, users and audit." />
      <Grid container spacing={2}>
        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Provider health</Typography>
              <Table size="small">
                <TableHead><TableRow><TableCell>Kind</TableCell><TableCell>Provider</TableCell><TableCell>Mode</TableCell><TableCell>Status</TableCell></TableRow></TableHead>
                <TableBody>
                  {Object.entries(providers).map(([kind, info]) => (
                    <TableRow key={kind}>
                      <TableCell>{kind}</TableCell>
                      <TableCell>{info.provider}</TableCell>
                      <TableCell><Chip size="small" label={info.mode} color="warning" /></TableCell>
                      <TableCell><Chip size="small" label={info.healthy ? 'up' : 'down'} color={info.healthy ? 'success' : 'error'} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Feature flags</Typography>
              <Table size="small">
                <TableBody>
                  {flags.map((f) => (
                    <TableRow key={f.key}>
                      <TableCell>{f.key}</TableCell>
                      <TableCell>{f.description}</TableCell>
                      <TableCell align="right">
                        <Switch checked={f.enabled} onChange={(e) => toggleFlag(f.key, e.target.checked)} inputProps={{ 'aria-label': `Toggle ${f.key}` }} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Ingestion runs</Typography>
              <Table size="small">
                <TableHead><TableRow><TableCell>Provider</TableCell><TableCell>Job</TableCell><TableCell>Status</TableCell><TableCell align="right">Written</TableCell></TableRow></TableHead>
                <TableBody>
                  {runs.slice(0, 10).map((r) => (
                    <TableRow key={r.id}>
                      <TableCell>{r.provider_name}</TableCell><TableCell>{r.job}</TableCell>
                      <TableCell><Chip size="small" label={r.status} color={r.status === 'success' ? 'success' : r.status === 'failed' ? 'error' : 'default'} /></TableCell>
                      <TableCell align="right">{r.records_written}</TableCell>
                    </TableRow>
                  ))}
                  {runs.length === 0 && <TableRow><TableCell colSpan={4}><Typography color="text.secondary">No runs recorded.</Typography></TableCell></TableRow>}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={6}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Users</Typography>
              <Table size="small">
                <TableHead><TableRow><TableCell>Email</TableCell><TableCell>Roles</TableCell><TableCell>Verified</TableCell></TableRow></TableHead>
                <TableBody>
                  {users.map((u) => (
                    <TableRow key={u.id}>
                      <TableCell>{u.email}</TableCell>
                      <TableCell>{u.roles.join(', ')}</TableCell>
                      <TableCell>{u.is_email_verified ? 'yes' : 'no'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h3" gutterBottom>Audit log (recent)</Typography>
              <Table size="small">
                <TableHead><TableRow><TableCell>Actor</TableCell><TableCell>Action</TableCell><TableCell>Target</TableCell><TableCell>When</TableCell></TableRow></TableHead>
                <TableBody>
                  {audit.slice(0, 15).map((a) => (
                    <TableRow key={a.id}>
                      <TableCell>{a.actor_email}</TableCell><TableCell>{a.action}</TableCell>
                      <TableCell>{a.target_type} {a.target_id}</TableCell><TableCell>{a.created_at}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
