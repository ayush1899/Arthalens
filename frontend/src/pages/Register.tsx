import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import {
  Alert, Box, Button, Card, CardContent, Link, Stack, TextField, Typography,
} from '@mui/material';
import { useLogin, useRegister } from '@/api/queries';
import { apiErrorMessage } from '@/api/client';

const schema = z.object({
  full_name: z.string().max(120).optional(),
  email: z.string().email('Enter a valid email'),
  password: z
    .string()
    .min(10, 'At least 10 characters')
    .regex(/[a-z]/, 'Add a lowercase letter')
    .regex(/[A-Z]/, 'Add an uppercase letter')
    .regex(/[0-9]/, 'Add a digit'),
});
type FormValues = z.infer<typeof schema>;

export default function Register() {
  const navigate = useNavigate();
  const registerMut = useRegister();
  const login = useLogin();
  const { register, handleSubmit, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  const onSubmit = (values: FormValues) => {
    registerMut.mutate(values, {
      onSuccess: () =>
        login.mutate(
          { email: values.email, password: values.password },
          { onSuccess: () => navigate('/', { replace: true }) },
        ),
    });
  };

  return (
    <Box sx={{ display: 'grid', placeItems: 'center', minHeight: '100vh', p: 2 }}>
      <Card sx={{ maxWidth: 440, width: '100%' }}>
        <CardContent>
          <Typography variant="h1" color="primary" sx={{ fontSize: '1.6rem', mb: 2 }}>
            Create your account
          </Typography>
          {registerMut.isError && (
            <Alert severity="error" sx={{ mb: 2 }}>{apiErrorMessage(registerMut.error)}</Alert>
          )}
          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <Stack spacing={2}>
              <TextField label="Full name" fullWidth {...register('full_name')} />
              <TextField
                label="Email" type="email" autoComplete="email" fullWidth
                error={!!errors.email} helperText={errors.email?.message}
                {...register('email')}
              />
              <TextField
                label="Password" type="password" autoComplete="new-password" fullWidth
                error={!!errors.password}
                helperText={errors.password?.message || 'Min 10 chars, mixed case and a digit'}
                {...register('password')}
              />
              <Button
                type="submit" variant="contained" size="large"
                disabled={registerMut.isPending || login.isPending}
              >
                Create account
              </Button>
            </Stack>
          </form>
          <Typography variant="body2" sx={{ mt: 2 }}>
            Already have an account? <Link component={RouterLink} to="/login">Sign in</Link>
          </Typography>
        </CardContent>
      </Card>
    </Box>
  );
}
