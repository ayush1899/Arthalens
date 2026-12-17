import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import ProtectedRoute from './components/ProtectedRoute';
import Login from './pages/Login';
import Register from './pages/Register';
import Overview from './pages/Overview';
import Markets from './pages/Markets';
import Stocks from './pages/Stocks';
import StockDetail from './pages/StockDetail';
import News from './pages/News';
import Gold from './pages/Gold';
import FixedDeposits from './pages/FixedDeposits';
import Portfolio from './pages/Portfolio';
import Watchlists from './pages/Watchlists';
import PaperTrading from './pages/PaperTrading';
import ForecastLab from './pages/ForecastLab';
import Alerts from './pages/Alerts';
import Learn from './pages/Learn';
import Settings from './pages/Settings';
import Admin from './pages/Admin';
import NotFound from './pages/NotFound';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Overview />} />
        <Route path="/markets" element={<Markets />} />
        <Route path="/stocks" element={<Stocks />} />
        <Route path="/stocks/:symbol" element={<StockDetail />} />
        <Route path="/news" element={<News />} />
        <Route path="/gold" element={<Gold />} />
        <Route path="/fixed-deposits" element={<FixedDeposits />} />
        <Route path="/portfolio" element={<Portfolio />} />
        <Route path="/watchlists" element={<Watchlists />} />
        <Route path="/paper-trading" element={<PaperTrading />} />
        <Route path="/forecast" element={<ForecastLab />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/learn" element={<Learn />} />
        <Route path="/settings" element={<Settings />} />
        <Route
          path="/admin"
          element={
            <ProtectedRoute requireAdmin>
              <Admin />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
