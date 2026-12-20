import { createTheme, alpha } from '@mui/material/styles';

function buildTheme(dark: boolean) {
  const primary = dark ? '#50ddc1' : '#007564';
  const paper = dark ? '#142131' : '#ffffff';
  const divider = dark ? '#2a3a4d' : '#dfe6ee';
  return createTheme({
    palette: {
      mode: dark ? 'dark' : 'light',
      primary: { main: primary },
      secondary: { main: dark ? '#a0bbff' : '#395bc7' },
      text: { primary: dark ? '#edf5ff' : '#14253b', secondary: dark ? '#abc0d4' : '#52667e' },
      success: { main: dark ? '#52dfb6' : '#007451' },
      error: { main: dark ? '#ff8896' : '#bf3249' },
      warning: { main: dark ? '#ffc366' : '#925800' },
      background: { default: dark ? '#0b1420' : '#f3f6fa', paper }, divider,
    },
    typography: {
      fontFamily: '"Inter", "Segoe UI", system-ui, sans-serif',
      h1: { fontSize: 'clamp(1.55rem, 3vw, 2.1rem)', fontWeight: 750, letterSpacing: '-.035em' },
      h2: { fontSize: '1.4rem', fontWeight: 700, letterSpacing: '-.02em' },
      h3: { fontSize: '1.12rem', fontWeight: 700, letterSpacing: '-.015em' },
      overline: { fontSize: '.69rem', fontWeight: 700, letterSpacing: '.09em', lineHeight: 1.6 },
      button: { textTransform: 'none', fontWeight: 650 },
    },
    shape: { borderRadius: 10 },
    components: {
      MuiCssBaseline: { styleOverrides: {
        body: { fontVariantNumeric: 'tabular-nums' },
        ':focus-visible': { outline: '3px solid ' + primary, outlineOffset: 2 },
        'main .MuiCardContent-root, main .MuiGrid-item': { minWidth: 0 },
        'main .MuiCardContent-root': { overflowX: 'auto' },
        'main .MuiTable-root': { fontVariantNumeric: 'tabular-nums' },
        'main .MuiTabs-root': { maxWidth: '100%' },
        'main .MuiTypography-root': { overflowWrap: 'anywhere' },
        '@media(max-width:600px)': {
          'main .MuiButton-root, main .MuiTab-root': { minHeight: 44 },
          'main .MuiCardContent-root': { padding: 14 },
          'main .MuiAlert-message': { overflowWrap: 'anywhere' },
          'main .MuiTableCell-root': { padding: '10px 12px' },
        },
        '@media(prefers-reduced-motion:reduce)': { '*, *::before, *::after': { transitionDuration: '0s !important', animationDuration: '0s !important' } },
      } },
      MuiButton: { defaultProps: { disableElevation: true } },
      MuiTabs: { defaultProps: { variant: 'scrollable', scrollButtons: 'auto', allowScrollButtonsMobile: true } },
      MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
      MuiCard: { styleOverrides: { root: { borderRadius: 16, border: '1px solid '+divider, boxShadow: '0 3px 10px rgba(15,38,65,.035)' } } },
      MuiAppBar: { styleOverrides: { root: { backgroundColor: alpha(paper,.96), backdropFilter: 'blur(16px)' } } },
      MuiListItemButton: { styleOverrides: { root: { borderRadius: 9, margin: '3px 10px', minHeight: 44,
        '&.Mui-selected': { backgroundColor: alpha(primary,.12), color: primary, '& .MuiTypography-root': { fontWeight: 700 }, '& .MuiListItemIcon-root': { color: primary } } } } },
      MuiTableCell: { styleOverrides: { root: { paddingTop: 12, paddingBottom: 12 }, head: { backgroundColor: alpha(primary,.045), fontWeight: 700 } } },
    },
  });
}
export const lightTheme = buildTheme(false);
export const darkTheme = buildTheme(true);
