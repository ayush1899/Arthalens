import { useState } from 'react';
import { Link as RouterLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  AppBar, Box, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText,
  Toolbar, Typography, Divider, Tooltip, Menu, MenuItem, useMediaQuery, Container,
} from '@mui/material';
import { useTheme } from '@mui/material/styles';
import MenuIcon from '@mui/icons-material/Menu';
import DarkModeIcon from '@mui/icons-material/DarkMode';
import LightModeIcon from '@mui/icons-material/LightMode';
import AccountCircleIcon from '@mui/icons-material/AccountCircle';
import DashboardIcon from '@mui/icons-material/Dashboard';
import ShowChartIcon from '@mui/icons-material/ShowChart';
import BusinessIcon from '@mui/icons-material/Business';
import ArticleIcon from '@mui/icons-material/Article';
import DiamondIcon from '@mui/icons-material/Diamond';
import SavingsIcon from '@mui/icons-material/Savings';
import PieChartIcon from '@mui/icons-material/PieChart';
import StarIcon from '@mui/icons-material/Star';
import CandlestickChartIcon from '@mui/icons-material/CandlestickChart';
import ScienceIcon from '@mui/icons-material/Science';
import NotificationsIcon from '@mui/icons-material/Notifications';
import SchoolIcon from '@mui/icons-material/School';
import SettingsIcon from '@mui/icons-material/Settings';
import AdminPanelSettingsIcon from '@mui/icons-material/AdminPanelSettings';
import DataModeBadge from './DataModeBadge';
import { useUi } from '@/store/ui';
import { useAuth } from '@/store/auth';
import { useLogout, useMeta } from '@/api/queries';

const DRAWER_WIDTH = 236;

const NAV = [
  { to: '/', label: 'Overview', icon: <DashboardIcon /> },
  { to: '/markets', label: 'Markets', icon: <ShowChartIcon /> },
  { to: '/stocks', label: 'Stocks', icon: <BusinessIcon /> },
  { to: '/news', label: 'News', icon: <ArticleIcon /> },
  { to: '/gold', label: 'Gold', icon: <DiamondIcon /> },
  { to: '/fixed-deposits', label: 'Fixed Deposits', icon: <SavingsIcon /> },
  { to: '/portfolio', label: 'Portfolio', icon: <PieChartIcon /> },
  { to: '/watchlists', label: 'Watchlists', icon: <StarIcon /> },
  { to: '/paper-trading', label: 'Paper Trading', icon: <CandlestickChartIcon /> },
  { to: '/forecast', label: 'Forecast Lab', icon: <ScienceIcon /> },
  { to: '/alerts', label: 'Alerts', icon: <NotificationsIcon /> },
  { to: '/learn', label: 'Learn', icon: <SchoolIcon /> },
  { to: '/settings', label: 'Settings', icon: <SettingsIcon /> },
];

export default function Layout() {
  const theme = useTheme();
  const isDesktop = useMediaQuery(theme.breakpoints.up('md'));
  const [mobileOpen, setMobileOpen] = useState(false);
  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null);
  const { mode, toggleMode } = useUi();
  const location = useLocation();
  const navigate = useNavigate();
  const user = useAuth((s) => s.user);
  const isAdmin = useAuth((s) => s.isAdmin);
  const logout = useLogout();
  const { data: meta } = useMeta();

  const nav = [...NAV];
  if (isAdmin()) nav.push({ to: '/admin', label: 'Admin', icon: <AdminPanelSettingsIcon /> });

  const drawer = (
    <Box role="navigation" aria-label="Main navigation">
      <Toolbar>
        <Box component="img" src="/arthalens-logo.svg" alt="" sx={{ width: 36, height: 36, mr: 1 }} />
        <Box>
          <Typography variant="h3" color="primary" sx={{ fontWeight: 800, lineHeight: 1 }}>
            {meta?.product_name ?? 'ArthaLens'}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Indian markets, clearly
          </Typography>
        </Box>
      </Toolbar>
      <Divider />
      <List>
        {nav.map((item) => {
          const selected =
            item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to);
          return (
            <ListItemButton
              key={item.to}
              component={RouterLink}
              to={item.to}
              selected={selected}
              aria-current={selected ? 'page' : undefined}
              onClick={() => setMobileOpen(false)}
            >
              <ListItemIcon sx={{ minWidth: 35 }}>{item.icon}</ListItemIcon>
              <ListItemText primaryTypographyProps={{ variant: 'body2' }} primary={item.label} />
            </ListItemButton>
          );
        })}
      </List>
    </Box>
  );

  return (
    <Box sx={{ display: 'flex' }}>
      <AppBar
        position="fixed"
        color="default"
        elevation={0}
        sx={{
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          borderBottom: `1px solid ${theme.palette.divider}`,
        }}
      >
        <Toolbar sx={{ gap: { xs: 0, sm: 1 }, px: { xs: 1.5, sm: 3 } }}>
          {!isDesktop && (
            <IconButton edge="start" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
              <MenuIcon />
            </IconButton>
          )}
          <Typography variant="body2" fontWeight={700} sx={{ flexGrow: 1, display: { xs: 'none', sm: 'block' } }}>
            {isDesktop ? 'Research workspace' : (meta?.product_name ?? 'ArthaLens')}
          </Typography>
          <Box sx={{ flexGrow: 1, display: { sm: 'none' } }} />
          <DataModeBadge />
          <Tooltip title={mode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}>
            <IconButton onClick={toggleMode} aria-label="Toggle colour theme">
              {mode === 'dark' ? <LightModeIcon /> : <DarkModeIcon />}
            </IconButton>
          </Tooltip>
          <IconButton onClick={(e) => setAnchorEl(e.currentTarget)} aria-label="Account menu">
            <AccountCircleIcon />
          </IconButton>
          <Menu anchorEl={anchorEl} open={!!anchorEl} onClose={() => setAnchorEl(null)}>
            <MenuItem disabled>{user?.email}</MenuItem>
            <MenuItem onClick={() => { setAnchorEl(null); navigate('/settings'); }}>
              Settings
            </MenuItem>
            <MenuItem
              onClick={() => {
                setAnchorEl(null);
                logout.mutate(undefined, { onSuccess: () => navigate('/login') });
              }}
            >
              Log out
            </MenuItem>
          </Menu>
        </Toolbar>
      </AppBar>

      <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
        <Drawer
          variant={isDesktop ? 'permanent' : 'temporary'}
          open={isDesktop ? true : mobileOpen}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{
            '& .MuiDrawer-paper': { width: DRAWER_WIDTH, boxSizing: 'border-box' },
          }}
        >
          {drawer}
        </Drawer>
      </Box>

      <Box component="main" sx={{ flexGrow: 1, minWidth: 0, width: { xs: '100%', md: `calc(100% - ${DRAWER_WIDTH}px)` } }}>
        <Toolbar />
        <Container maxWidth="xl" sx={{ py: { xs: 2, md: 3 }, px: { xs: 1.5, sm: 3, lg: 4 } }}>
          <a href="#main-content" className="skip-link" style={{ position: 'absolute', left: -9999 }}>
            Skip to content
          </a>
          <div id="main-content">
            <Outlet />
          </div>
          <Typography
            component="footer"
            variant="caption"
            color="text.secondary"
            sx={{ display: 'block', textAlign: 'center', mt: 4, pb: 1 }}
          >
            Built by Ayush Ranjan Srivastava · Jarvis Web Technologies
          </Typography>
        </Container>
      </Box>
    </Box>
  );
}
