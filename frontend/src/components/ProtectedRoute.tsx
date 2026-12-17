import { type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { CircularProgress, Box } from '@mui/material';
import { useAuth } from '@/store/auth';
import { useBootstrapSession } from '@/api/queries';

export default function ProtectedRoute({
  children,
  requireAdmin = false,
}: {
  children: ReactNode;
  requireAdmin?: boolean;
}) {
  const location = useLocation();
  const user = useAuth((s) => s.user);
  const { isLoading } = useBootstrapSession();

  if (!user && isLoading) {
    return (
      <Box display="flex" justifyContent="center" py={8}>
        <CircularProgress aria-label="Loading session" />
      </Box>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (requireAdmin && !user.roles.includes('admin')) {
    return <Navigate to="/" replace />;
  }

  return <>{children}</>;
}
