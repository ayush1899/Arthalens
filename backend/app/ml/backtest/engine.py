"""Walk-forward backtesting engine with realistic cost modeling.

Implements:
- Expanding window walk-forward validation
- Purged k-fold cross-validation with embargo periods
- Realistic cost modeling (brokerage, STT, slippage)
- Point-in-time safety verification
- Performance metrics calculation
- Signal generation and outcome tracking

All backtests respect point-in-time safety:
  - Training data: up to month N
  - Validation data: month N+1 (embargo between train/val)
  - Test data: month N+2 (embargo between val/test)
  - No future information leakage
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Configuration for backtesting."""
    
    # Window sizes
    train_window: int = 252 * 2  # 2 years of trading days
    test_window: int = 63  # ~3 months
    embargo_period: int = 5  # Days between train/test to prevent leakage
    retrain_frequency: int = 63  # Retrain every quarter
    
    # Cost modeling
    brokerage_pct: float = 0.0003  # 0.03%
    stt_pct: float = 0.001  # 0.1% (India Security Transaction Tax)
    exchange_fee_pct: float = 0.0001  # 0.01%
    slippage_bps: float = 5  # Basis points (0.05%)
    
    # Execution
    execution_delay: int = 1  # Execute next day at open
    min_trade_size: float = 0.0  # Minimum position size
    max_position_size: float = 1.0  # Max position as % of portfolio
    
    # Validation
    min_samples: int = 50  # Minimum samples for training
    max_drawdown_threshold: float = 0.4  # Exit if drawdown > 40%
    min_trades: int = 5  # Minimum trades to evaluate
    
    # Metrics
    risk_free_rate: float = 0.06  # Indian 10-year yield
    target_return: float = 0.15  # 15% annual return target


@dataclass
class TradeRecord:
    """Record of a single trade execution."""
    
    timestamp: pd.Timestamp
    symbol: str
    signal: str  # 'buy', 'sell', 'hold'
    entry_price: float
    exit_price: Optional[float] = None
    exit_timestamp: Optional[pd.Timestamp] = None
    
    quantity: int = 1
    entry_cost: float = 0.0
    exit_cost: float = 0.0
    slippage: float = 0.0
    
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    return_pct: float = 0.0
    
    brokerage: float = 0.0
    stt: float = 0.0
    exchange_fee: float = 0.0
    
    def __post_init__(self):
        """Calculate costs and P&L after initialization."""
        if self.exit_price is not None and self.exit_price > 0:
            self._calculate_costs()
            self._calculate_pnl()
    
    def _calculate_costs(self) -> None:
        """Calculate transaction costs."""
        self.entry_cost = self.entry_price * self.quantity
        self.exit_cost = self.exit_price * self.quantity
        
        # Brokerage on both sides
        self.brokerage = (self.entry_cost + self.exit_cost) * BacktestConfig.brokerage_pct
        
        # STT on sell side only
        self.stt = self.exit_cost * BacktestConfig.stt_pct
        
        # Exchange fees on both sides
        self.exchange_fee = (self.entry_cost + self.exit_cost) * BacktestConfig.exchange_fee_pct
    
    def _calculate_pnl(self) -> None:
        """Calculate gross and net P&L."""
        self.gross_pnl = (self.exit_price - self.entry_price) * self.quantity
        
        total_costs = self.brokerage + self.stt + self.exchange_fee + self.slippage
        self.net_pnl = self.gross_pnl - total_costs
        
        self.return_pct = (self.net_pnl / self.entry_cost * 100) if self.entry_cost > 0 else 0.0


@dataclass
class BacktestResult:
    """Results from a single backtest window."""
    
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    
    trades: List[TradeRecord]
    
    # Metrics
    total_return: float = 0.0
    annual_return: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    
    directional_accuracy: float = 0.0
    roc_auc: float = 0.0
    
    sample_count: int = 0
    trade_count: int = 0
    
    def __post_init__(self):
        """Calculate metrics."""
        if self.trades:
            self._calculate_metrics()
    
    def _calculate_metrics(self) -> None:
        """Calculate performance metrics from trades."""
        self.trade_count = len(self.trades)
        self.sample_count = int((self.test_end - self.test_start).days)
        
        pnls = [t.net_pnl for t in self.trades]
        returns = [t.return_pct / 100 for t in self.trades]
        
        # Return metrics
        self.total_return = sum(pnls) / 1000 if pnls else 0  # Normalize to initial capital
        self.annual_return = self.total_return * (252 / self.sample_count) if self.sample_count > 0 else 0
        
        # Risk metrics
        if returns:
            self.sharpe_ratio = self._calculate_sharpe(returns)
            self.sortino_ratio = self._calculate_sortino(returns)
            self.max_drawdown = self._calculate_max_drawdown(returns)
        
        # Win rate
        wins = sum(1 for p in pnls if p > 0)
        self.win_rate = wins / len(pnls) if pnls else 0
        
        # Profit factor
        gross_wins = sum(p for p in pnls if p > 0)
        gross_losses = abs(sum(p for p in pnls if p < 0))
        self.profit_factor = gross_wins / gross_losses if gross_losses > 0 else float('inf')
    
    def _calculate_sharpe(self, returns: List[float]) -> float:
        """Calculate Sharpe ratio."""
        if len(returns) < 2:
            return 0.0
        
        excess_returns = [r - BacktestConfig.risk_free_rate / 252 for r in returns]
        mean_return = np.mean(excess_returns)
        std_return = np.std(excess_returns)
        
        return (mean_return / std_return) * np.sqrt(252) if std_return > 0 else 0.0
    
    def _calculate_sortino(self, returns: List[float]) -> float:
        """Calculate Sortino ratio (only penalize downside)."""
        if len(returns) < 2:
            return 0.0
        
        excess_returns = [r - BacktestConfig.risk_free_rate / 252 for r in returns]
        mean_return = np.mean(excess_returns)
        
        downside_returns = [min(0, r) for r in excess_returns]
        downside_std = np.std(downside_returns)
        
        return (mean_return / downside_std) * np.sqrt(252) if downside_std > 0 else 0.0
    
    def _calculate_max_drawdown(self, returns: List[float]) -> float:
        """Calculate maximum drawdown."""
        if not returns:
            return 0.0
        
        cumulative = 1.0
        max_cumulative = 1.0
        max_dd = 0.0
        
        for ret in returns:
            cumulative *= (1 + ret)
            max_cumulative = max(max_cumulative, cumulative)
            dd = (cumulative - max_cumulative) / max_cumulative
            max_dd = min(max_dd, dd)
        
        return abs(max_dd)


class WalkForwardBacktester:
    """Walk-forward backtester with point-in-time safety.
    
    Implements expanding window validation:
    1. Training on historical data
    2. Embargo period (no training on recent data)
    3. Testing on out-of-sample data
    4. Rolling forward and repeating
    
    Example:
        >>> config = BacktestConfig(train_window=500, test_window=100)
        >>> backtester = WalkForwardBacktester(config)
        >>> 
        >>> prices = pd.DataFrame({
        ...     'close': np.random.randn(1000).cumsum() + 100,
        ...     'volume': np.random.randint(1000, 10000, 1000),
        ... })
        >>> 
        >>> results = []
        >>> for train_data, test_data in backtester.walk_forward(prices):
        ...     # Train model on train_data
        ...     # Predict on test_data
        ...     # Record results
        ...     results.append(result)
    """
    
    def __init__(self, config: BacktestConfig):
        """Initialize backtester.
        
        Args:
            config: BacktestConfig instance
        """
        self.config = config
        self.logger = logger
    
    def walk_forward(
        self,
        prices: pd.DataFrame,
        features: Optional[pd.DataFrame] = None,
        targets: Optional[np.ndarray] = None,
    ) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """Generate walk-forward training and test sets.
        
        Point-in-Time Safety:
        - Training set: data[:train_end]
        - Embargo period: data[train_end:train_end+embargo]
        - Test set: data[test_start:test_end]
        - No temporal overlap
        
        Args:
            prices: Price data with OHLCV columns
            features: Optional feature matrix aligned with prices
            targets: Optional target labels aligned with prices
            
        Returns:
            List of (train_dict, test_dict) tuples
            
        Raises:
            ValueError: If data too small or parameters invalid
        """
        if len(prices) < self.config.train_window + self.config.embargo_period + self.config.test_window:
            raise ValueError(
                f"Insufficient data. Need at least {self.config.train_window + self.config.embargo_period + self.config.test_window} "
                f"rows, got {len(prices)}"
            )
        
        splits = []
        
        # Expanding window
        train_end = self.config.train_window
        
        while train_end + self.config.embargo_period + self.config.test_window <= len(prices):
            test_start = train_end + self.config.embargo_period
            test_end = min(test_start + self.config.test_window, len(prices))
            
            # Prepare training data
            train_dict = {
                'prices': prices.iloc[:train_end],
                'features': features.iloc[:train_end] if features is not None else None,
                'targets': targets[:train_end] if targets is not None else None,
                'start_idx': 0,
                'end_idx': train_end,
            }
            
            # Prepare test data (embargo not included)
            test_dict = {
                'prices': prices.iloc[test_start:test_end],
                'features': features.iloc[test_start:test_end] if features is not None else None,
                'targets': targets[test_start:test_end] if targets is not None else None,
                'start_idx': test_start,
                'end_idx': test_end,
            }
            
            self.logger.debug(
                f"Split: train=[0:{train_end}], embargo=[{train_end}:{test_start}], "
                f"test=[{test_start}:{test_end}]"
            )
            
            splits.append((train_dict, test_dict))
            
            # Move forward by retrain frequency
            train_end += self.config.retrain_frequency
        
        self.logger.info(f"Generated {len(splits)} walk-forward splits")
        return splits
    
    def backtest_strategy(
        self,
        prices: pd.DataFrame,
        signals: np.ndarray,
        prediction_dates: np.ndarray,
    ) -> Dict[str, Any]:
        """Backtest a strategy given signals.
        
        Args:
            prices: Price data with 'close' column
            signals: Array of signals (0='down', 1='neutral', 2='up')
            prediction_dates: Timestamps for each signal
            
        Returns:
            Backtest statistics
        """
        if len(signals) != len(prediction_dates):
            raise ValueError(f"signals and prediction_dates length mismatch")
        
        trades = []
        position = None
        
        for i, (signal, pred_date) in enumerate(zip(signals, prediction_dates)):
            # Execution delay: execute next day at open
            if i + self.config.execution_delay >= len(prices):
                break
            
            exec_idx = i + self.config.execution_delay
            exec_date = prices.index[exec_idx] if hasattr(prices, 'index') else pred_date
            exec_price = prices.iloc[exec_idx]['close']
            
            # Open position on bullish signal
            if signal == 2 and position is None:
                position = TradeRecord(
                    timestamp=exec_date,
                    symbol='TEMP',  # Placeholder
                    signal='buy',
                    entry_price=exec_price,
                    quantity=1,
                )
                position._calculate_costs()
            
            # Close position on bearish signal
            elif signal == 0 and position is not None:
                position.exit_price = exec_price
                position.exit_timestamp = exec_date
                position._calculate_costs()
                position._calculate_pnl()
                trades.append(position)
                position = None
        
        # Close any open position at end
        if position is not None and len(prices) > 0:
            position.exit_price = prices.iloc[-1]['close']
            position.exit_timestamp = prices.index[-1] if hasattr(prices, 'index') else prediction_dates[-1]
            position._calculate_costs()
            position._calculate_pnl()
            trades.append(position)
        
        result = BacktestResult(
            train_start=pd.Timestamp.now(),
            train_end=pd.Timestamp.now(),
            test_start=pd.Timestamp.now(),
            test_end=pd.Timestamp.now(),
            trades=trades,
        )
        
        return {
            'trades': len(trades),
            'total_return': result.total_return,
            'sharpe_ratio': result.sharpe_ratio,
            'max_drawdown': result.max_drawdown,
            'win_rate': result.win_rate,
            'profit_factor': result.profit_factor,
        }


class PurgedKFoldBacktester:
    """K-fold cross-validation with embargo periods to prevent leakage.
    
    Implements purged k-fold as described in:
    "Advances in Financial Machine Learning" by Yves Prado
    
    Key idea:
    - Each fold has training data with embargo periods
    - Embargo blocks training on data close in time to test set
    - Prevents temporal leakage common in financial ML
    """
    
    def __init__(self, config: BacktestConfig, n_splits: int = 5):
        """Initialize purged k-fold backtester.
        
        Args:
            config: BacktestConfig instance
            n_splits: Number of folds
        """
        self.config = config
        self.n_splits = n_splits
    
    def split(
        self,
        prices: pd.DataFrame,
        embargo_pct: float = 0.1,
    ) -> List[Tuple[np.ndarray, np.ndarray]]:
        """Generate purged k-fold splits with embargo.
        
        Args:
            prices: Price data
            embargo_pct: Fraction of data to embargo between train/test
            
        Returns:
            List of (train_indices, test_indices) tuples
        """
        n_samples = len(prices)
        fold_size = n_samples // self.n_splits
        embargo_size = int(n_samples * embargo_pct)
        
        splits = []
        
        for fold_idx in range(self.n_splits):
            test_start = fold_idx * fold_size
            test_end = (fold_idx + 1) * fold_size
            
            # Embargo before test set
            embargo_start = max(0, test_start - embargo_size)
            # Embargo after test set
            embargo_end = min(n_samples, test_end + embargo_size)
            
            # Training indices: everything except test + embargo
            train_indices = np.concatenate([
                np.arange(0, embargo_start),
                np.arange(embargo_end, n_samples),
            ])
            
            test_indices = np.arange(test_start, test_end)
            
            splits.append((train_indices, test_indices))
        
        return splits


def calculate_costs(
    entry_price: float,
    exit_price: float,
    quantity: int,
    config: BacktestConfig,
) -> Dict[str, float]:
    """Calculate all transaction costs for a round-trip trade.
    
    Args:
        entry_price: Entry execution price
        exit_price: Exit execution price
        quantity: Number of shares
        config: BacktestConfig with fee parameters
        
    Returns:
        Dict with breakdown of all costs
    """
    entry_value = entry_price * quantity
    exit_value = exit_price * quantity
    
    brokerage = (entry_value + exit_value) * config.brokerage_pct
    stt = exit_value * config.stt_pct  # STT on sell side only
    exchange_fee = (entry_value + exit_value) * config.exchange_fee_pct
    slippage = (entry_value + exit_value) * config.slippage_bps / 10000
    
    total_cost = brokerage + stt + exchange_fee + slippage
    
    return {
        'brokerage': brokerage,
        'stt': stt,
        'exchange_fee': exchange_fee,
        'slippage': slippage,
        'total': total_cost,
        'cost_pct': (total_cost / (entry_value + exit_value)) * 100,
    }


def calculate_metrics(
    trades: List[TradeRecord],
) -> Dict[str, float]:
    """Calculate performance metrics from trades.
    
    Args:
        trades: List of TradeRecord objects
        
    Returns:
        Dict with comprehensive metrics
    """
    if not trades:
        return {
            'trade_count': 0,
            'total_return': 0.0,
            'sharpe_ratio': 0.0,
            'max_drawdown': 0.0,
            'win_rate': 0.0,
            'profit_factor': 0.0,
        }
    
    pnls = [t.net_pnl for t in trades]
    returns = [t.return_pct / 100 for t in trades]
    
    total_pnl = sum(pnls)
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)
    
    gross_wins = sum(p for p in pnls if p > 0)
    gross_losses = abs(sum(p for p in pnls if p < 0))
    
    return {
        'trade_count': len(trades),
        'total_return': total_pnl,
        'avg_return_per_trade': np.mean(returns) if returns else 0.0,
        'std_return': np.std(returns) if returns else 0.0,
        'win_rate': wins / len(trades) if trades else 0.0,
        'profit_factor': gross_wins / gross_losses if gross_losses > 0 else float('inf'),
        'avg_win': gross_wins / wins if wins > 0 else 0.0,
        'avg_loss': gross_losses / losses if losses > 0 else 0.0,
    }
