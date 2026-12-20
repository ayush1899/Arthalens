import { createTheme, type ThemeOptions } from '@mui/material/styles';

// Palette tuned for WCAG-AA contrast. Up/down also use distinct shapes/labels in
// the UI (see a11y.ts) so colour is never the only signal.
const shared: ThemeOptions = {
  typography: {
    fontFamily: '"Inter", "Segoe UI", Roboto, system-ui, sans-serif',
    h1: { fontSize: '2rem', fontWeight: 700 },
    h2: { fontSize: '1.5rem', fontWeight: 700 },
    h3: { fontSize: '1.25rem', fontWeight: 600 },
  },
  shape: { borderRadius: 14 },
  components: {
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
    MuiCard: { styleOverrides: { root: { borderRadius: 16 } } },
    MuiAppBar: { styleOverrides: { root: { backdropFilter: 'blur(14px)' } } },
    MuiListItemButton: { styleOverrides: { root: { borderRadius: 10, margin: '2px 8px', '&.Mui-selected': { fontWeight: 700 } } } },
    MuiTableCell: { styleOverrides: { root: { paddingTop: 12, paddingBottom: 12 } } },
  },
};

export const lightTheme = createTheme({
  ...shared,
  palette: {
    mode: 'light',
    primary: { main: '#1b5e20' }, // deep green (trust, Indian markets)
    secondary: { main: '#8d6e00' },
    success: { main: '#1b7f37' },
    error: { main: '#b3261e' },
    warning: { main: '#9a6700' },
    background: { default: '#f2f5f3', paper: '#ffffff' },
  },
});

export const darkTheme = createTheme({
  ...shared,
  palette: {
    mode: 'dark',
    primary: { main: '#81c784' },
    secondary: { main: '#e0b84c' },
    success: { main: '#66bb6a' },
    error: { main: '#ef5350' },
    warning: { main: '#ffb74d' },
    background: { default: '#0e1116', paper: '#161b22' },
  },
});
