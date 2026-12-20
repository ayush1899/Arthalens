"""Risk Metrics Calculator - Calculate portfolio-level risk metrics.

Implements:
- Value at Risk (VaR) - 3 methods
- Conditional Value at Risk (CVaR)
- Expected Shortfall
- Portfolio volatility
- Beta vs benchmark
- Correlation analysis

Point-in-Time Safe:
- Use historical data only
- No forward-looking estimates
- Explicit lookback windows
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from enum import Enum

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


class VaRMethod(str, Enum):
    """Value at Risk calculation methods."""
    
    PARAMETRIC = "parametric"  # Assumes normal distribution
    HISTORICAL = "historical"  # Empirical quantile
    MONTE_CARLO = "monte_carlo"  # Simulation-based


@dataclass
class RiskMetrics:
    """Complete risk metrics."""
    
    symbol_or_portfolio: str
    
    # Value at Risk
    var_95: float  # 95% confidence
    var_99: float  # 99% confidence
    
    # Conditional Value at Risk
    cvar_95: float  # Expected loss beyond 95% VaR
    cvar_99: float  # Expected loss beyond 99% VaR
    
    # Volatility
    daily_volatility: float
    annual_volatility: float
    
    # Beta (if benchmark provided)
    beta: Optional[float] = None
    alpha: Optional[float] = None
    
    # Correlation
    correlation_with_benchmark: Optional[float] = None
    
    # Sharpe Ratio
    sharpe_ratio: float = 0.0
    
    # Maximum Drawdown
    max_drawdown: float = 0.0
    
    # Calculated timestamp
    calculated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class DrawdownMetrics:
    """Drawdown analysis."""
    
    symbol: str
    
    # Maximum drawdown
    max_drawdown: float  # Worst peak-to-trough decline
    max_drawdown_duration_days: int  # Days to recover
    
    # Current drawdown
    current_drawdown: float
    
    # Number of drawdowns > 10%
    drawdowns_above_10pct: int
    
    # Average time to recover
    avg_recovery_days: float


@dataclass
class CorrelationMatrix:
    """Correlation analysis between holdings."""
    
    symbols: List[str]
    correlation_matrix: np.ndarray  # NxN correlation matrix
    
    # Statistics
    avg_correlation: float
    max_correlation: float
    min_correlation: float
    
    # High correlation pairs (> 0.8)
    high_correlation_pairs: List[Tuple[str, str, float]]


class RiskMetricsCalculator:
    """Calculate portfolio-level risk metrics.
    
    Methods:
    - Value at Risk (parametric, historical, Monte Carlo)
    - Conditional Value at Risk
    - Volatility calculation
    - Beta and alpha
    - Correlation analysis
    - Sharpe ratio
    - Maximum drawdown
    
    Example:
        >>> calculator = RiskMetricsCalculator()
        >>> metrics = calculator.calculate_risk_metrics(
        ...     returns=daily_returns,
        ...     confidence=0.95,
        ... )
    """
    
    def __init__(self, risk_free_rate: float = 0.02):
        """Initialize risk calculator.
        
        Args:
            risk_free_rate: Annual risk-free rate (default 2%)
        """
        self.logger = logger
        self.risk_free_rate = risk_free_rate
    
    def calculate_var_parametric(
        self,
        returns: np.ndarray,
        confidence: float = 0.95,
    ) -> float:
        """Calculate VaR using parametric method (assumes normality).
        
        Args:
            returns: Historical returns
            confidence: Confidence level (0.95 or 0.99)
            
        Returns:
            VaR as negative value (loss)
        """
        mean_return = np.mean(returns)
        std_return = np.std(returns)
        
        # Z-score for confidence level
        z_score = stats.norm.ppf(1 - confidence)
        
        # VaR = mean + std * z_score
        var = mean_return + std_return * z_score
        
        return var
    
    def calculate_var_historical(
        self,
        returns: np.ndarray,
        confidence: float = 0.95,
    ) -> float:
        """Calculate VaR using historical method.
        
        Args:
            returns: Historical returns
            confidence: Confidence level (0.95 or 0.99)
            
        Returns:
            VaR as negative value (loss)
        """
        # VaR = quantile at (1 - confidence)
        quantile = 1 - confidence
        var = np.quantile(returns, quantile)
        
        return var
    
    def calculate_var_monte_carlo(
        self,
        returns: np.ndarray,
        confidence: float = 0.95,
        num_simulations: int = 10000,
    ) -> float:
        """Calculate VaR using Monte Carlo simulation.
        
        Args:
            returns: Historical returns
            confidence: Confidence level
            num_simulations: Number of simulations
            
        Returns:
            VaR as negative value (loss)
        """
        mean_return = np.mean(returns)
        std_return = np.std(returns)
        
        # Generate simulations
        simulated_returns = np.random.normal(
            mean_return,
            std_return,
            num_simulations,
        )
        
        # VaR = quantile
        quantile = 1 - confidence
        var = np.quantile(simulated_returns, quantile)
        
        return var
    
    def calculate_cvar(
        self,
        returns: np.ndarray,
        confidence: float = 0.95,
    ) -> float:
        """Calculate Conditional Value at Risk (CVaR).
        
        CVaR = average loss beyond VaR threshold
        
        Args:
            returns: Historical returns
            confidence: Confidence level
            
        Returns:
            CVaR (expected loss beyond VaR)
        """
        var = self.calculate_var_historical(returns, confidence)
        
        # Losses beyond VaR
        losses_beyond_var = returns[returns <= var]
        
        if len(losses_beyond_var) == 0:
            return var
        
        cvar = np.mean(losses_beyond_var)
        
        return cvar
    
    def calculate_volatility(
        self,
        returns: np.ndarray,
        periods_per_year: int = 252,
    ) -> Tuple[float, float]:
        """Calculate daily and annual volatility.
        
        Args:
            returns: Historical daily returns
            periods_per_year: Trading days per year (default 252)
            
        Returns:
            Tuple of (daily_vol, annual_vol)
        """
        daily_vol = np.std(returns)
        annual_vol = daily_vol * np.sqrt(periods_per_year)
        
        return daily_vol, annual_vol
    
    def calculate_beta(
        self,
        portfolio_returns: np.ndarray,
        benchmark_returns: np.ndarray,
    ) -> Tuple[float, float]:
        """Calculate beta and alpha vs benchmark.
        
        Beta = covariance(portfolio, benchmark) / variance(benchmark)
        Alpha = portfolio_return - (risk_free + beta * (benchmark_return - risk_free))
        
        Args:
            portfolio_returns: Portfolio daily returns
            benchmark_returns: Benchmark daily returns
            
        Returns:
            Tuple of (beta, alpha)
        """
        # Covariance
        covariance = np.cov(portfolio_returns, benchmark_returns)[0, 1]
        benchmark_variance = np.var(benchmark_returns)
        
        if benchmark_variance == 0:
            return 0.0, 0.0
        
        beta = covariance / benchmark_variance
        
        # Alpha
        daily_rf = self.risk_free_rate / 252
        portfolio_mean = np.mean(portfolio_returns)
        benchmark_mean = np.mean(benchmark_returns)
        
        alpha = portfolio_mean - (daily_rf + beta * (benchmark_mean - daily_rf))
        
        return beta, alpha
    
    def calculate_correlation_matrix(
        self,
        returns_dict: Dict[str, np.ndarray],
    ) -> CorrelationMatrix:
        """Calculate correlation matrix for holdings.
        
        Args:
            returns_dict: Symbol -> returns array dict
            
        Returns:
            CorrelationMatrix with analysis
        """
        symbols = list(returns_dict.keys())
        returns_data = np.array([returns_dict[s] for s in symbols]).T
        
        # Calculate correlation
        corr_matrix = np.corrcoef(returns_data.T)
        
        # Statistics
        # Mask diagonal for average (excluding self-correlation)
        mask = ~np.eye(len(symbols), dtype=bool)
        avg_corr = np.mean(corr_matrix[mask])
        max_corr = np.max(corr_matrix[mask])
        min_corr = np.min(corr_matrix[mask])
        
        # High correlation pairs
        high_corr_pairs = []
        for i in range(len(symbols)):
            for j in range(i+1, len(symbols)):
                if corr_matrix[i, j] > 0.8:
                    high_corr_pairs.append(
                        (symbols[i], symbols[j], corr_matrix[i, j])
                    )
        
        return CorrelationMatrix(
            symbols=symbols,
            correlation_matrix=corr_matrix,
            avg_correlation=avg_corr,
            max_correlation=max_corr,
            min_correlation=min_corr,
            high_correlation_pairs=high_corr_pairs,
        )
    
    def calculate_sharpe_ratio(
        self,
        returns: np.ndarray,
        periods_per_year: int = 252,
    ) -> float:
        """Calculate Sharpe ratio.
        
        Sharpe = (mean_return - rf) / std_return * sqrt(periods)
        
        Args:
            returns: Historical returns
            periods_per_year: Trading periods per year
            
        Returns:
            Sharpe ratio
        """
        daily_rf = self.risk_free_rate / periods_per_year
        excess_returns = returns - daily_rf
        
        mean_excess = np.mean(excess_returns)
        std_excess = np.std(excess_returns)
        
        if std_excess == 0:
            return 0.0
        
        sharpe = (mean_excess / std_excess) * np.sqrt(periods_per_year)
        
        return sharpe
    
    def calculate_max_drawdown(
        self,
        returns: np.ndarray,
    ) -> float:
        """Calculate maximum drawdown.
        
        Args:
            returns: Historical returns
            
        Returns:
            Maximum drawdown (negative value)
        """
        # Cumulative returns
        cumulative = np.cumprod(1 + returns) - 1
        
        # Running maximum
        running_max = np.maximum.accumulate(cumulative)
        
        # Drawdown from running max
        drawdown = (cumulative - running_max) / (1 + running_max)
        
        return np.min(drawdown)
    
    def calculate_drawdown_metrics(
        self,
        returns: np.ndarray,
        threshold: float = 0.1,
    ) -> DrawdownMetrics:
        """Calculate detailed drawdown metrics.
        
        Args:
            returns: Historical returns
            threshold: Drawdown threshold (10%)
            
        Returns:
            DrawdownMetrics
        """
        cumulative = np.cumprod(1 + returns) - 1
        running_max = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - running_max) / (1 + running_max)
        
        # Max drawdown
        max_dd = np.min(drawdown)
        
        # Find recovery time for max drawdown
        max_dd_idx = np.argmin(drawdown)
        recovery_time = 0
        for i in range(max_dd_idx + 1, len(drawdown)):
            if drawdown[i] >= max_dd * 0.9:  # 90% recovery
                recovery_time = i - max_dd_idx
                break
        
        # Current drawdown
        current_dd = drawdown[-1]
        
        # Count drawdowns above threshold
        dd_above_threshold = np.sum(drawdown < -threshold)
        
        # Average recovery time
        recoveries = []
        in_drawdown = False
        start_idx = 0
        
        for i, dd in enumerate(drawdown):
            if dd < -0.05 and not in_drawdown:  # 5% threshold
                in_drawdown = True
                start_idx = i
            elif dd >= 0 and in_drawdown:  # Recovered
                recoveries.append(i - start_idx)
                in_drawdown = False
        
        avg_recovery = np.mean(recoveries) if recoveries else 0
        
        return DrawdownMetrics(
            symbol='portfolio',
            max_drawdown=max_dd,
            max_drawdown_duration_days=recovery_time,
            current_drawdown=current_dd,
            drawdowns_above_10pct=dd_above_threshold,
            avg_recovery_days=avg_recovery,
        )
    
    def calculate_risk_metrics(
        self,
        returns: np.ndarray,
        benchmark_returns: Optional[np.ndarray] = None,
        confidence_levels: List[float] = None,
    ) -> RiskMetrics:
        """Calculate complete risk metrics.
        
        Args:
            returns: Historical returns
            benchmark_returns: Optional benchmark returns
            confidence_levels: Confidence levels (default [0.95, 0.99])
            
        Returns:
            RiskMetrics
        """
        if confidence_levels is None:
            confidence_levels = [0.95, 0.99]
        
        # VaR
        var_95 = self.calculate_var_historical(returns, 0.95)
        var_99 = self.calculate_var_historical(returns, 0.99)
        
        # CVaR
        cvar_95 = self.calculate_cvar(returns, 0.95)
        cvar_99 = self.calculate_cvar(returns, 0.99)
        
        # Volatility
        daily_vol, annual_vol = self.calculate_volatility(returns)
        
        # Beta/Alpha
        beta, alpha = None, None
        correlation = None
        if benchmark_returns is not None and len(benchmark_returns) == len(returns):
            beta, alpha = self.calculate_beta(returns, benchmark_returns)
            correlation = np.corrcoef(returns, benchmark_returns)[0, 1]
        
        # Sharpe
        sharpe = self.calculate_sharpe_ratio(returns)
        
        # Drawdown
        max_dd = self.calculate_max_drawdown(returns)
        
        return RiskMetrics(
            symbol_or_portfolio='portfolio',
            var_95=var_95,
            var_99=var_99,
            cvar_95=cvar_95,
            cvar_99=cvar_99,
            daily_volatility=daily_vol,
            annual_volatility=annual_vol,
            beta=beta,
            alpha=alpha,
            correlation_with_benchmark=correlation,
            sharpe_ratio=sharpe,
            max_drawdown=max_dd,
        )
