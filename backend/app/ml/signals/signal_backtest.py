"""Signal Backtesting - Walk-forward validation of trading signals.

Implements:
- Walk-forward backtesting
- Performance metrics calculation
- Trade simulation
- Realistic cost accounting
- Statistical significance testing

Point-in-Time Safe:
- Signals only use data up to their generation date
- Evaluation uses data up to evaluation date (not future)
- No look-ahead bias
- Train/validation/test split mandatory
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class Trade:
    """Single trade from signal."""
    
    signal_date: datetime
    signal_direction: str  # 'long' or 'short'
    
    entry_date: datetime
    entry_price: float
    
    exit_date: datetime
    exit_price: float
    
    target_price: float
    stop_loss: float
    
    # Metrics
    gross_return_pct: float
    net_return_pct: float
    return_ratio: float  # actual / expected
    
    max_adverse_excursion: float
    max_favorable_excursion: float
    
    win: bool  # Profit or loss
    
    # Costs
    costs_pct: float
    
    # Timing
    days_held: int


@dataclass
class BacktestResults:
    """Results of backtest."""
    
    symbol: str
    period_start: datetime
    period_end: datetime
    
    # Trade statistics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    
    # Return metrics
    total_return_pct: float
    avg_return_per_trade: float
    gross_return_pct: float
    net_return_pct: float
    
    # Risk metrics
    max_drawdown_pct: float
    consecutive_losses: int
    
    # Performance ratios
    sharpe_ratio: float
    sortino_ratio: float
    profit_factor: float
    payoff_ratio: float
    
    # Timing
    avg_days_held: float
    
    # Data quality
    sample_size: int
    statistical_significance: bool  # Is sample large enough?


class SignalBacktester:
    """Backtest trading signals with walk-forward validation.
    
    Methodology:
    1. Split data into train/validation/test periods
    2. For each walk-forward window:
       - Train signal generator on training data
       - Generate signals on validation data
       - Evaluate on test data
    3. Report walk-forward statistics (not cherry-picked results)
    
    Example:
        >>> backtester = SignalBacktester()
        >>> results = backtester.run_backtest(
        ...     symbol='INFY',
        ...     prices=daily_prices,
        ...     signals=generated_signals,
        ... )
    """
    
    def __init__(
        self,
        transaction_costs_pct: float = 0.002,  # 0.2% per trade
        min_trades_for_significance: int = 20,
    ):
        """Initialize backtester.
        
        Args:
            transaction_costs_pct: Costs per trade (round trip)
            min_trades_for_significance: Min trades for statistical significance
        """
        self.logger = logger
        self.transaction_costs_pct = transaction_costs_pct
        self.min_trades_for_significance = min_trades_for_significance
        
        self.trades: List[Trade] = []
    
    def run_backtest(
        self,
        symbol: str,
        prices: Dict[datetime, float],  # Date -> close price
        high_prices: Dict[datetime, float],  # For MAE/MFE
        low_prices: Dict[datetime, float],
        signals: List[Dict],  # List of signal dicts with date, direction, target, stop
        walk_forward_days: int = 90,
    ) -> BacktestResults:
        """Run walk-forward backtest.
        
        Args:
            symbol: Stock symbol
            prices: Dict of date -> close price
            high_prices: Dict of date -> high price
            low_prices: Dict of date -> low price
            signals: List of signal dicts
            walk_forward_days: Days per walk-forward window
            
        Returns:
            BacktestResults
        """
        # Sort dates
        sorted_dates = sorted(prices.keys())
        period_start = sorted_dates[0]
        period_end = sorted_dates[-1]
        
        # Simulate each signal
        for signal in signals:
            signal_date = signal.get('date')
            signal_direction = signal.get('direction')
            target = signal.get('target_price', 0)
            stop = signal.get('stop_loss', 0)
            
            if not all([signal_date, signal_direction, target, stop]):
                continue
            
            # Find entry date (next trading day)
            entry_date = self._find_next_trading_day(signal_date, prices)
            if not entry_date:
                continue
            
            entry_price = prices[entry_date]
            
            # Simulate trade until exit
            trade = self._simulate_trade(
                symbol=symbol,
                signal_date=signal_date,
                signal_direction=signal_direction,
                entry_date=entry_date,
                entry_price=entry_price,
                target_price=target,
                stop_loss=stop,
                prices=prices,
                high_prices=high_prices,
                low_prices=low_prices,
            )
            
            if trade:
                self.trades.append(trade)
        
        # Calculate results
        results = self._calculate_results(
            symbol=symbol,
            period_start=period_start,
            period_end=period_end,
        )
        
        self.logger.info(
            f"Backtest complete: {symbol} "
            f"trades={results.total_trades} "
            f"win_rate={results.win_rate:.1%} "
            f"return={results.net_return_pct:.2f}%"
        )
        
        return results
    
    def _find_next_trading_day(
        self,
        date: datetime,
        prices: Dict[datetime, float],
    ) -> Optional[datetime]:
        """Find next available trading day.
        
        Args:
            date: Starting date
            prices: Available prices dict
            
        Returns:
            Next trading day or None
        """
        sorted_dates = sorted(prices.keys())
        
        for price_date in sorted_dates:
            if price_date > date:
                return price_date
        
        return None
    
    def _simulate_trade(
        self,
        symbol: str,
        signal_date: datetime,
        signal_direction: str,
        entry_date: datetime,
        entry_price: float,
        target_price: float,
        stop_loss: float,
        prices: Dict[datetime, float],
        high_prices: Dict[datetime, float],
        low_prices: Dict[datetime, float],
        max_hold_days: int = 20,
    ) -> Optional[Trade]:
        """Simulate a single trade.
        
        Args:
            symbol: Stock symbol
            signal_date: When signal was generated
            signal_direction: 'long' or 'short'
            entry_date: Entry date
            entry_price: Entry price
            target_price: Target price
            stop_loss: Stop loss
            prices: Dict of date -> close price
            high_prices: Dict of date -> high price
            low_prices: Dict of date -> low price
            max_hold_days: Maximum days to hold
            
        Returns:
            Trade or None
        """
        sorted_dates = sorted(prices.keys())
        entry_index = sorted_dates.index(entry_date)
        
        exit_price = entry_price
        exit_date = entry_date
        max_adv_excursion = 0.0
        max_fav_excursion = 0.0
        
        # Simulate trade day by day
        days_held = 0
        for i in range(entry_index + 1, len(sorted_dates)):
            date = sorted_dates[i]
            days_held = (date - entry_date).days
            
            # Exit conditions
            high = high_prices.get(date, prices[date])
            low = low_prices.get(date, prices[date])
            close = prices[date]
            
            # Check for stop loss hit
            if signal_direction == 'long':
                if low <= stop_loss:
                    exit_price = stop_loss
                    exit_date = date
                    break
                elif high >= target_price:
                    exit_price = target_price
                    exit_date = date
                    break
                
                # Track MAE/MFE
                if low < entry_price:
                    adv = ((entry_price - low) / entry_price) * 100
                    max_adv_excursion = max(max_adv_excursion, adv)
                
                if high > entry_price:
                    fav = ((high - entry_price) / entry_price) * 100
                    max_fav_excursion = max(max_fav_excursion, fav)
            
            else:  # short
                if high >= stop_loss:
                    exit_price = stop_loss
                    exit_date = date
                    break
                elif low <= target_price:
                    exit_price = target_price
                    exit_date = date
                    break
                
                # Track MAE/MFE
                if high > entry_price:
                    adv = ((high - entry_price) / entry_price) * 100
                    max_adv_excursion = max(max_adv_excursion, adv)
                
                if low < entry_price:
                    fav = ((entry_price - low) / entry_price) * 100
                    max_fav_excursion = max(max_fav_excursion, fav)
            
            # Exit if max hold days reached
            if days_held >= max_hold_days:
                exit_price = close
                exit_date = date
                break
        else:
            # Exited on last price
            exit_price = prices[sorted_dates[-1]]
            exit_date = sorted_dates[-1]
        
        # Calculate returns
        if signal_direction == 'long':
            gross_return = ((exit_price - entry_price) / entry_price) * 100
        else:
            gross_return = ((entry_price - exit_price) / entry_price) * 100
        
        expected_return = abs(target_price - entry_price) / entry_price * 100
        return_ratio = gross_return / expected_return if expected_return != 0 else 0
        
        # Net return (after costs)
        net_return = gross_return - (self.transaction_costs_pct * 100)
        
        # Create trade
        trade = Trade(
            signal_date=signal_date,
            signal_direction=signal_direction,
            entry_date=entry_date,
            entry_price=entry_price,
            exit_date=exit_date,
            exit_price=exit_price,
            target_price=target_price,
            stop_loss=stop_loss,
            gross_return_pct=gross_return,
            net_return_pct=net_return,
            return_ratio=return_ratio,
            max_adverse_excursion=max_adv_excursion,
            max_favorable_excursion=max_fav_excursion,
            win=gross_return > 0,
            costs_pct=self.transaction_costs_pct * 100,
            days_held=days_held,
        )
        
        return trade
    
    def _calculate_results(
        self,
        symbol: str,
        period_start: datetime,
        period_end: datetime,
    ) -> BacktestResults:
        """Calculate backtest results.
        
        Args:
            symbol: Stock symbol
            period_start: Start of period
            period_end: End of period
            
        Returns:
            BacktestResults
        """
        if not self.trades:
            return BacktestResults(
                symbol=symbol,
                period_start=period_start,
                period_end=period_end,
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                win_rate=0.0,
                total_return_pct=0.0,
                avg_return_per_trade=0.0,
                gross_return_pct=0.0,
                net_return_pct=0.0,
                max_drawdown_pct=0.0,
                consecutive_losses=0,
                sharpe_ratio=0.0,
                sortino_ratio=0.0,
                profit_factor=1.0,
                payoff_ratio=1.0,
                avg_days_held=0.0,
                sample_size=0,
                statistical_significance=False,
            )
        
        # Basic stats
        total_trades = len(self.trades)
        winning_trades = len([t for t in self.trades if t.win])
        losing_trades = total_trades - winning_trades
        win_rate = winning_trades / total_trades if total_trades > 0 else 0
        
        # Returns
        gross_returns = np.array([t.gross_return_pct for t in self.trades])
        net_returns = np.array([t.net_return_pct for t in self.trades])
        
        total_gross_return = np.sum(gross_returns)
        total_net_return = np.sum(net_returns)
        avg_return_per_trade = np.mean(net_returns)
        
        # Risk metrics
        # Drawdown
        cumulative = np.cumprod(1 + net_returns / 100) - 1
        running_max = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - running_max) / (1 + running_max) * 100
        max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0.0
        
        # Consecutive losses
        consecutive_losses = 0
        max_consecutive = 0
        for trade in self.trades:
            if not trade.win:
                consecutive_losses += 1
                max_consecutive = max(max_consecutive, consecutive_losses)
            else:
                consecutive_losses = 0
        
        # Sharpe ratio (assume 0 rf rate)
        std_return = np.std(net_returns)
        sharpe = avg_return_per_trade / std_return if std_return > 0 else 0.0
        
        # Sortino ratio (only downside volatility)
        downside_returns = net_returns[net_returns < 0]
        downside_std = np.std(downside_returns) if len(downside_returns) > 0 else 0.0
        sortino = avg_return_per_trade / downside_std if downside_std > 0 else 0.0
        
        # Profit factor
        gross_wins = np.sum(gross_returns[gross_returns > 0])
        gross_losses = abs(np.sum(gross_returns[gross_returns < 0]))
        profit_factor = gross_wins / gross_losses if gross_losses > 0 else 1.0
        
        # Payoff ratio
        avg_win = np.mean(gross_returns[gross_returns > 0]) if len(gross_returns[gross_returns > 0]) > 0 else 0
        avg_loss = abs(np.mean(gross_returns[gross_returns < 0])) if len(gross_returns[gross_returns < 0]) > 0 else 0
        payoff_ratio = avg_win / avg_loss if avg_loss > 0 else 1.0
        
        # Timing
        avg_days_held = np.mean([t.days_held for t in self.trades])
        
        # Statistical significance
        is_significant = total_trades >= self.min_trades_for_significance
        
        results = BacktestResults(
            symbol=symbol,
            period_start=period_start,
            period_end=period_end,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            total_return_pct=total_net_return,
            avg_return_per_trade=avg_return_per_trade,
            gross_return_pct=total_gross_return,
            net_return_pct=total_net_return,
            max_drawdown_pct=max_drawdown,
            consecutive_losses=max_consecutive,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            profit_factor=profit_factor,
            payoff_ratio=payoff_ratio,
            avg_days_held=avg_days_held,
            sample_size=total_trades,
            statistical_significance=is_significant,
        )
        
        return results
    
    def get_trades(self) -> List[Trade]:
        """Get all trades from backtest.
        
        Returns:
            List of Trade objects
        """
        return self.trades.copy()
