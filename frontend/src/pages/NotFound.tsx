import { Box, Button, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';

export default function NotFound() {
  return (
    <Box sx={{ textAlign: 'center', py: 8 }}>
      <Typography variant="h1" sx={{ fontSize: '3rem' }}>404</Typography>
      <Typography color="text.secondary" sx={{ mb: 2 }}>This page could not be found.</Typography>
      <Button component={RouterLink} to="/" variant="contained">Back to Overview</Button>
    </Box>
  );
}
