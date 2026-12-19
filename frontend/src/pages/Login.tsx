import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Link as RouterLink, useLocation, useNavigate } from 'react-router-dom';
import {
  Alert, Box, Button, Card, CardContent, Link, Stack, TextField, Typography,
} from '@mui/material';
import { useLogin } from '@/api/queries';
import { apiErrorMessage } from '@/api/client';

const schema = z.object({
  email: z.string().email('Enter a valid email'),
  password: z.string().min(1, 'Password is required'),
  totp: z.string().optional(),
});
type FormValues = z.infer<typeof schema>;

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const login = useLogin();
  const { register, handleSubmit, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });
  const from = (location.state as { from?: string })?.from || '/';

  const onSubmit = (values: FormValues) => {
    login.mutate(values, { onSuccess: () => navigate(from, { replace: true }) });
  };

  return (
    <Box sx={{ display: 'grid', placeItems: 'center', minHeight: '100vh', p: 2 }}>
      <Card sx={{ maxWidth: 420, width: '100%' }}>
        <CardContent>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 0.5 }}>
            <Box component="img" src="/arthalens-logo.svg" alt="" sx={{ width: 48, height: 48 }} />
            <Typography variant="h1" color="primary" sx={{ fontSize: '1.6rem' }}>
              ArthaLens
            </Typography>
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 0.5 }}>
            Indian market intelligence · See the market clearly
          </Typography>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 2 }}>
            By Ayush Ranjan Srivastava · Jarvis Web Technologies
          </Typography>

          {login.isError && <Alert severity="error" sx={{ mb: 2 }}>{apiErrorMessage(login.error)}</Alert>}

          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <Stack spacing={2}>
              <TextField
                label="Email" type="email" autoComplete="email" fullWidth
                error={!!errors.email} helperText={errors.email?.message}
                {...register('email')}
              />
              <TextField
                label="Password" type="password" autoComplete="current-password" fullWidth
                error={!!errors.password} helperText={errors.password?.message}
                {...register('password')}
              />
              <TextField
                label="MFA code (if enabled)" fullWidth {...register('totp')}
              />
              <Button type="submit" variant="contained" size="large" disabled={login.isPending}>
                {login.isPending ? 'Signing in…' : 'Sign in'}
              </Button>
            </Stack>
          </form>

          <Typography variant="body2" sx={{ mt: 2 }}>
            New here? <Link component={RouterLink} to="/register">Create an account</Link>
          </Typography>

          <Alert severity="info" sx={{ mt: 2 }}>
            Demo logins (after seeding):<br />
            <strong>user@example.com</strong> / User@12345<br />
            <strong>admin@example.com</strong> / Admin@12345
          </Alert>
        </CardContent>
      </Card>
    </Box>
  );
}
