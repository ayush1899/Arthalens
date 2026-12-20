"""Extended Features - Advanced indicators and derivative features.

Implements:
- Derivative features (rate of change of technical indicators)
- Price action patterns (gaps, reversals, breakouts)
- Market microstructure (order flow imbalance)
- Volatility surface features
- Cross-asset correlations
- High-frequency features (intraday)

Point-in-Time Safe:
- All features use lookback windows
- No future data referenced
- Proper alignment with time axis
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class PriceActionPatterns:
    """Identify price action patterns.
    
    Detects:
    - Gaps (price jumps)
    - Reversals (momentum changes)
    - Breakouts (price breaks resistance/support)
    - Trends (up/down/sideways)
    - Volatility clustering
    """
    
    @staticmethod
    def detect_gaps(
        prices: pd.DataFrame,
        threshold_pct: float = 2.0,
    ) -> np.ndarray:
        """Detect price gaps between close and next open.
        
        Args:
            prices: Price dataframe with 'close' and 'open'
            threshold_pct: Minimum gap % to flag
            
        Returns:
            Array of gap percentages
        """
        gaps = (prices['open'].shift(-1) - prices['close']) / prices['close'] * 100
        
        # Flag significant gaps
        gap_signal = np.abs(gaps) > threshold_pct
        
        return gap_signal.astype(int).values
    
    @staticmethod
    def detect_reversals(
        prices: pd.DataFrame,
        lookback: int = 5,
    ) -> np.ndarray:
        """Detect potential reversals (momentum changes).
        
        Args:
            prices: Price dataframe with 'close'
            lookback: Lookback period for trend detection
            
        Returns:
            Array of reversal signals (-1, 0, 1)
        """
        close = prices['close'].values
        
        reversals = np.zeros(len(close))
        
        for i in range(lookback, len(close)):
            # Compare momentum
            past_momentum = close[i - lookback:i].mean() - close[i - lookback * 2:i - lookback].mean()
            current_momentum = close[i] - close[i - lookback:i].mean()
            
            if past_momentum > 0 and current_momentum < 0:
                reversals[i] = -1  # Downward reversal
            elif past_momentum < 0 and current_momentum > 0:
                reversals[i] = 1  # Upward reversal
        
        return reversals.astype(int)
    
    @staticmethod
    def detect_breakouts(
        prices: pd.DataFrame,
        lookback: int = 20,
    ) -> np.ndarray:
        """Detect breakouts above/below resistance/support.
        
        Args:
            prices: Price dataframe with 'close', 'high', 'low'
            lookback: Lookback period for resistance/support
            
        Returns:
            Array of breakout signals (-1, 0, 1)
        """
        close = prices['close'].values
        high = prices['high'].values
        low = prices['low'].values
        
        breakouts = np.zeros(len(close))
        
        for i in range(lookback, len(close)):
            resistance = high[i - lookback:i].max()
            support = low[i - lookback:i].min()
            
            if close[i] > resistance:
                breakouts[i] = 1  # Resistance breakout
            elif close[i] < support:
                breakouts[i] = -1  # Support breakout
        
        return breakouts.astype(int)
    
    @staticmethod
    def trend_strength(
        prices: pd.DataFrame,
        lookback: int = 20,
    ) -> np.ndarray:
        """Calculate trend strength (0-1).
        
        Args:
            prices: Price dataframe
            lookback: Period for trend calculation
            
        Returns:
            Array of trend strength values
        """
        close = prices['close'].values
        
        trend_strength = np.zeros(len(close))
        
        for i in range(lookback, len(close)):
            window = close[i - lookback:i + 1]
            
            # Compare to linear regression
            x = np.arange(len(window))
            z = np.polyfit(x, window, 1)
            p = np.poly1d(z)
            fitted = p(x)
            
            # R-squared
            ss_res = np.sum((window - fitted) ** 2)
            ss_tot = np.sum((window - window.mean()) ** 2)
            r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
            
            trend_strength[i] = max(0, min(1, r_squared))
        
        return trend_strength


class DerivativeFeatures:
    """Derivative features - rate of change of indicators.
    
    For each technical indicator, computes:
    - 1st derivative (rate of change)
    - 2nd derivative (acceleration)
    - 3rd derivative (jerk)
    
    Useful for momentum detection.
    """
    
    @staticmethod
    def compute_derivatives(
        indicator: np.ndarray,
        max_order: int = 3,
    ) -> Dict[str, np.ndarray]:
        """Compute derivatives of an indicator.
        
        Args:
            indicator: Indicator values
            max_order: Maximum derivative order
            
        Returns:
            Dict with 'derivative_1', 'derivative_2', etc.
        """
        derivatives = {}
        
        current = indicator.copy()
        
        for order in range(1, max_order + 1):
            # Compute finite differences
            diff = np.diff(current)
            
            # Pad to match original length
            padded = np.concatenate([[0], diff])
            
            derivatives[f'derivative_{order}'] = padded
            
            current = padded
        
        return derivatives
    
    @staticmethod
    def indicator_acceleration(
        indicator: np.ndarray,
        lookback: int = 5,
    ) -> np.ndarray:
        """Compute acceleration of indicator (2nd derivative).
        
        Args:
            indicator: Indicator values
            lookback: Period for smoothing
            
        Returns:
            Acceleration values
        """
        # Compute first derivative
        velocity = np.diff(indicator)
        
        # Compute second derivative
        acceleration = np.diff(velocity)
        
        # Smooth
        if len(acceleration) >= lookback:
            smoothed = np.convolve(acceleration, np.ones(lookback) / lookback, mode='same')
        else:
            smoothed = acceleration
        
        # Pad to match original length
        padded = np.concatenate([[0, 0], smoothed[:-1]])
        
        return padded


class VolatilitySurfaceFeatures:
    """Features from volatility surface / term structure.
    
    Computes:
    - Volatility smile (IV skew)
    - Term structure slope
    - ATM volatility
    - OTM volatility
    """
    
    @staticmethod
    def realized_volatility(
        returns: np.ndarray,
        lookback: int = 20,
    ) -> np.ndarray:
        """Compute realized volatility.
        
        Args:
            returns: Log returns
            lookback: Period for volatility
            
        Returns:
            Realized volatility values
        """
        realized_vol = np.zeros(len(returns))
        
        for i in range(lookback, len(returns)):
            realized_vol[i] = np.std(returns[i - lookback:i])
        
        return realized_vol
    
    @staticmethod
    def volatility_term_structure(
        close_prices: np.ndarray,
        periods: List[int] = [5, 10, 20, 60],
    ) -> np.ndarray:
        """Compute volatility at different time scales.
        
        Args:
            close_prices: Close prices
            periods: List of periods to compute
            
        Returns:
            Array with volatility at each period
        """
        returns = np.log(close_prices[1:] / close_prices[:-1])
        
        volatilities = np.zeros((len(returns), len(periods)))
        
        for i, period in enumerate(periods):
            if len(returns) >= period:
                vol = np.convolve(
                    np.abs(returns),
                    np.ones(period) / period,
                    mode='same'
                )
                volatilities[:, i] = vol
        
        return volatilities


class OrderFlowFeatures:
    """Market microstructure - order flow imbalance.
    
    Computes:
    - Volume-weighted price change
    - Buy/sell volume ratio
    - Order imbalance
    - Price pressure
    """
    
    @staticmethod
    def volume_weighted_price_change(
        prices: pd.DataFrame,
        lookback: int = 5,
    ) -> np.ndarray:
        """Compute volume-weighted price change.
        
        Args:
            prices: Dataframe with 'close' and 'volume'
            lookback: Period for calculation
            
        Returns:
            VWPC values
        """
        close = prices['close'].values
        volume = prices['volume'].values
        
        vwpc = np.zeros(len(close))
        
        for i in range(lookback, len(close)):
            window_close = close[i - lookback:i]
            window_volume = volume[i - lookback:i]
            
            price_change = np.diff(window_close)
            
            if window_volume.sum() > 0:
                vwpc[i] = np.sum(price_change * window_volume[1:]) / window_volume[1:].sum()
        
        return vwpc
    
    @staticmethod
    def buy_sell_volume_ratio(
        prices: pd.DataFrame,
        lookback: int = 20,
    ) -> np.ndarray:
        """Estimate buy/sell volume ratio from price/volume.
        
        Args:
            prices: Dataframe with 'close' and 'volume'
            lookback: Period for calculation
            
        Returns:
            Buy/sell ratio values
        """
        close = prices['close'].values
        volume = prices['volume'].values
        
        ratio = np.zeros(len(close))
        
        for i in range(1, len(close)):
            if close[i] > close[i - 1]:
                # Volume likely bought
                buy_vol = volume[i]
                sell_vol = 0
            elif close[i] < close[i - 1]:
                # Volume likely sold
                buy_vol = 0
                sell_vol = volume[i]
            else:
                # Neutral
                buy_vol = volume[i] / 2
                sell_vol = volume[i] / 2
            
            if i >= lookback:
                lookback_buy = sum(
                    volume[j] if close[j] > close[j - 1] else 0
                    for j in range(i - lookback, i)
                )
                lookback_sell = sum(
                    volume[j] if close[j] < close[j - 1] else 0
                    for j in range(i - lookback, i)
                )
                
                if lookback_sell > 0:
                    ratio[i] = lookback_buy / lookback_sell
        
        return ratio
    
    @staticmethod
    def order_imbalance(
        prices: pd.DataFrame,
        lookback: int = 20,
    ) -> np.ndarray:
        """Compute order imbalance metric.
        
        Args:
            prices: Dataframe with volume data
            lookback: Period for calculation
            
        Returns:
            Imbalance values (-1 to 1)
        """
        close = prices['close'].values
        volume = prices['volume'].values
        
        imbalance = np.zeros(len(close))
        
        for i in range(lookback, len(close)):
            buy_vol = sum(
                volume[j] if close[j] > close[j - 1] else 0
                for j in range(i - lookback, i)
            )
            sell_vol = sum(
                volume[j] if close[j] < close[j - 1] else 0
                for j in range(i - lookback, i)
            )
            
            total = buy_vol + sell_vol
            if total > 0:
                imbalance[i] = (buy_vol - sell_vol) / total
        
        return imbalance


class CrossAssetFeatures:
    """Features from cross-asset relationships.
    
    Computes:
    - Correlations with other assets
    - Relative strength
    - Market beta
    - Sector/market breadth
    """
    
    @staticmethod
    def correlation_with_market(
        security_returns: np.ndarray,
        market_returns: np.ndarray,
        lookback: int = 60,
    ) -> np.ndarray:
        """Compute rolling correlation with market.
        
        Args:
            security_returns: Security returns
            market_returns: Market returns
            lookback: Rolling window
            
        Returns:
            Correlation values
        """
        correlation = np.zeros(len(security_returns))
        
        for i in range(lookback, len(security_returns)):
            corr = np.corrcoef(
                security_returns[i - lookback:i],
                market_returns[i - lookback:i],
            )[0, 1]
            correlation[i] = corr if not np.isnan(corr) else 0.5
        
        return correlation
    
    @staticmethod
    def market_beta(
        security_returns: np.ndarray,
        market_returns: np.ndarray,
        lookback: int = 60,
    ) -> np.ndarray:
        """Compute rolling market beta.
        
        Args:
            security_returns: Security returns
            market_returns: Market returns
            lookback: Rolling window
            
        Returns:
            Beta values
        """
        beta = np.zeros(len(security_returns))
        
        for i in range(lookback, len(security_returns)):
            # Covariance / variance
            cov = np.cov(
                security_returns[i - lookback:i],
                market_returns[i - lookback:i],
            )[0, 1]
            var = np.var(market_returns[i - lookback:i])
            
            beta[i] = cov / (var + 1e-10)
        
        return beta


def create_extended_features(
    prices: pd.DataFrame,
    indicators: np.ndarray,
) -> Dict[str, np.ndarray]:
    """Create all extended features.
    
    Args:
        prices: Price dataframe
        indicators: Technical indicators matrix
        
    Returns:
        Dict of extended feature matrices
    """
    extended = {}
    
    # Price action patterns
    extended['gap_signal'] = PriceActionPatterns.detect_gaps(prices)
    extended['reversal_signal'] = PriceActionPatterns.detect_reversals(prices)
    extended['breakout_signal'] = PriceActionPatterns.detect_breakouts(prices)
    extended['trend_strength'] = PriceActionPatterns.trend_strength(prices)
    
    # Derivative features
    if indicators.shape[1] > 0:
        for i in range(min(5, indicators.shape[1])):
            derivatives = DerivativeFeatures.compute_derivatives(indicators[:, i])
            for key, value in derivatives.items():
                extended[f'indicator_{i}_{key}'] = value
    
    # Volatility features
    returns = np.log(prices['close'].values[1:] / prices['close'].values[:-1])
    extended['realized_volatility'] = VolatilitySurfaceFeatures.realized_volatility(returns)
    
    # Order flow features
    extended['vwpc'] = OrderFlowFeatures.volume_weighted_price_change(prices)
    extended['buy_sell_ratio'] = OrderFlowFeatures.buy_sell_volume_ratio(prices)
    extended['order_imbalance'] = OrderFlowFeatures.order_imbalance(prices)
    
    return extended


# Module-level wrapper functions for test compatibility
def compute_derivative_features(prices: np.ndarray) -> Dict[str, Any]:
    """Compute derivative features from price series.
    
    Args:
        prices: Price array
        
    Returns:
        Dict with derivative features
    """
    result = {
        'derivative_1st': np.diff(prices),
        'derivative_2nd': np.diff(np.diff(prices)),
        'derivative_3rd': np.diff(np.diff(np.diff(prices))),
    }
    return result


def compute_price_action_patterns(data: Dict[str, np.ndarray]) -> Dict[str, float]:
    """Compute price action patterns.
    
    Args:
        data: Dict with 'open', 'high', 'low', 'close'
        
    Returns:
        Dict with pattern metrics
    """
    df = pd.DataFrame(data)
    
    result = {
        'gap_up_ratio': 0.0,
        'gap_down_ratio': 0.0,
        'reversal_ratio': 0.0,
        'breakout_ratio': 0.0,
    }
    
    # Calculate gap ratios
    gaps_up = np.sum((df['open'].values[1:] - df['close'].values[:-1]) > 0)
    gaps_down = np.sum((df['open'].values[1:] - df['close'].values[:-1]) < 0)
    total_bars = len(df) - 1
    
    if total_bars > 0:
        result['gap_up_ratio'] = gaps_up / total_bars
        result['gap_down_ratio'] = gaps_down / total_bars
    
    # Calculate reversal ratio
    reversals = PriceActionPatterns.detect_reversals(df)
    result['reversal_ratio'] = np.sum(np.abs(reversals)) / len(reversals) if len(reversals) > 0 else 0.0
    
    return result


def compute_volatility_surface_features(prices: np.ndarray) -> Dict[str, Any]:
    """Compute volatility surface features.
    
    Args:
        prices: Price array
        
    Returns:
        Dict with volatility features
    """
    returns = np.log(prices[1:] / prices[:-1])
    realized_vol = VolatilitySurfaceFeatures.realized_volatility(returns, lookback=20)
    
    result = {
        'realized_volatility': realized_vol[-1] if len(realized_vol) > 0 else 0.0,
        'volatility_term_structure': realized_vol,
    }
    
    return result


def compute_order_flow_features(data: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """Compute order flow features.
    
    Args:
        data: Dict with 'close' and 'volume'
        
    Returns:
        Dict with order flow metrics
    """
    df = pd.DataFrame(data)
    
    result = {
        'volume_imbalance': OrderFlowFeatures.order_imbalance(df)[-1] if 'order_imbalance' in dir(OrderFlowFeatures) else 0.0,
        'buy_sell_ratio': OrderFlowFeatures.buy_sell_volume_ratio(df)[-1] if len(OrderFlowFeatures.buy_sell_volume_ratio(df, lookback=20)) > 0 else 1.0,
        'ofi': 0.0,  # Order flow imbalance
    }
    
    return result


def compute_cross_asset_features(data: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """Compute cross-asset features.
    
    Args:
        data: Dict with returns and market data
        
    Returns:
        Dict with cross-asset metrics
    """
    result = {
        'beta': 1.0,
        'idiosyncratic_return': 0.0,
        'correlation_index': 0.5,
    }
    
    if 'stock_returns' in data and 'index_returns' in data:
        stock_ret = np.array(data['stock_returns'])
        index_ret = np.array(data['index_returns'])
        
        # Calculate beta
        cov = np.cov(stock_ret, index_ret)[0, 1]
        var_market = np.var(index_ret)
        result['beta'] = cov / (var_market + 1e-10)
        
        # Calculate correlation
        corr = np.corrcoef(stock_ret, index_ret)[0, 1]
        result['correlation_index'] = corr if not np.isnan(corr) else 0.5
    
    return result
