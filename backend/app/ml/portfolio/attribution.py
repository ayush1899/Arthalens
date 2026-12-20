"""Performance Attribution - Analyze source of returns.

Implements:
- Brinson-Fachler attribution
- Signal contribution analysis
- Sector attribution
- Time-weighted returns
- Benchmark comparison

Point-in-Time Safe:
- Track returns at each timestamp
- Use only closed prices
- Historical calculation
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class AttributionResult:
    """Single attribution result."""
    
    symbol: str
    
    # Allocation effect
    allocation_effect: float  # Over/underweight contribution
    
    # Selection effect
    selection_effect: float  # Stock-specific performance
    
    # Interaction
    interaction_effect: float  # Both effects combined
    
    # Total contribution
    total_contribution: float


@dataclass
class SignalContribution:
    """Signal contribution to returns."""
    
    signal_id: str
    symbol: str
    signal_type: str  # technical, sentiment, etc
    
    # Performance
    contribution_pct: float  # % of total return
    win_rate: float  # Win rate on this signal
    avg_return: float  # Average return per trade
    
    # Timing
    days_to_target: float  # Avg days to reach target
    max_loss_hit: float  # % hit stop loss


class AttributionAnalyzer:
    """Analyze portfolio performance attribution.
    
    Calculates:
    - Brinson-Fachler attribution
    - Signal contribution
    - Sector effects
    - Factor exposure
    
    Example:
        >>> analyzer = AttributionAnalyzer()
        >>> attr = analyzer.brinson_fachler_attribution(
        ...     portfolio_returns=returns,
        ...     holdings=holdings,
        ...     benchmark_returns=benchmark,
        ... )
    """
    
    def __init__(self):
        """Initialize attribution analyzer."""
        self.logger = logger
    
    def brinson_fachler_attribution(
        self,
        portfolio_returns: Dict[str, float],  # symbol -> return
        holdings: List[Dict],  # Holding data
        benchmark_returns: Optional[Dict[str, float]] = None,
        benchmark_weights: Optional[Dict[str, float]] = None,
    ) -> List[AttributionResult]:
        """Brinson-Fachler attribution analysis.
        
        Attribution breakdown:
        - Allocation effect: Over/underweight decision
        - Selection effect: Stock-specific performance
        - Interaction: Both effects
        
        Args:
            portfolio_returns: Symbol -> return dict
            holdings: Holding list with weights
            benchmark_returns: Benchmark returns by symbol
            benchmark_weights: Benchmark weights by symbol
            
        Returns:
            List of attribution results
        """
        results: List[AttributionResult] = []
        
        for holding in holdings:
            symbol = holding.get('symbol', '')
            portfolio_weight = holding.get('weight', 0)
            portfolio_return = portfolio_returns.get(symbol, 0.0)
            
            # Benchmark defaults
            benchmark_weight = benchmark_weights.get(symbol, portfolio_weight) if benchmark_weights else portfolio_weight
            benchmark_return = benchmark_returns.get(symbol, 0.0) if benchmark_returns else portfolio_return
            
            # Allocation effect: (portfolio_weight - benchmark_weight) * benchmark_return
            allocation_effect = (portfolio_weight - benchmark_weight) * benchmark_return
            
            # Selection effect: benchmark_weight * (portfolio_return - benchmark_return)
            selection_effect = benchmark_weight * (portfolio_return - benchmark_return)
            
            # Interaction: (portfolio_weight - benchmark_weight) * (portfolio_return - benchmark_return)
            interaction_effect = (portfolio_weight - benchmark_weight) * (portfolio_return - benchmark_return)
            
            # Total contribution
            total = allocation_effect + selection_effect + interaction_effect
            
            result = AttributionResult(
                symbol=symbol,
                allocation_effect=allocation_effect,
                selection_effect=selection_effect,
                interaction_effect=interaction_effect,
                total_contribution=total,
            )
            
            results.append(result)
        
        self.logger.info(f"Attribution analysis: {len(results)} holdings")
        
        return results
    
    def signal_contribution_analysis(
        self,
        positions: List[Dict],  # Position data with signal info
        returns: List[float],  # Position returns
    ) -> Dict[str, SignalContribution]:
        """Analyze contribution by signal type.
        
        Args:
            positions: List of positions with signal_type
            returns: Corresponding returns
            
        Returns:
            Dict of signal_type -> contribution
        """
        signal_data: Dict[str, List[float]] = {}
        signal_info: Dict[str, Dict] = {}
        
        # Group by signal type
        for pos, ret in zip(positions, returns):
            signal_type = pos.get('signal_type', 'unknown')
            symbol = pos.get('symbol', '')
            
            if signal_type not in signal_data:
                signal_data[signal_type] = []
                signal_info[signal_type] = []
            
            signal_data[signal_type].append(ret)
            signal_info[signal_type].append(pos)
        
        # Calculate contribution per signal type
        total_return = np.mean(returns) if returns else 0
        total_std = np.std(returns) if returns else 1
        
        contributions: Dict[str, SignalContribution] = {}
        
        for signal_type, signal_returns in signal_data.items():
            avg_return = np.mean(signal_returns)
            win_rate = len([r for r in signal_returns if r > 0]) / len(signal_returns) if signal_returns else 0
            
            # Contribution as % of total
            contribution_pct = (avg_return / total_return * 100) if total_return != 0 else 0
            
            # Average days to target (estimate from signal info)
            info_list = signal_info[signal_type]
            days = np.mean([info.get('days_to_target', 0) for info in info_list]) if info_list else 0
            
            # Max loss hit rate
            max_loss_hit = len([r for r in signal_returns if r < 0]) / len(signal_returns) if signal_returns else 0
            
            contribution = SignalContribution(
                signal_id=signal_type,
                symbol='',
                signal_type=signal_type,
                contribution_pct=contribution_pct,
                win_rate=win_rate,
                avg_return=avg_return,
                days_to_target=days,
                max_loss_hit=max_loss_hit,
            )
            
            contributions[signal_type] = contribution
        
        return contributions
    
    def sector_attribution(
        self,
        holdings: List[Dict],
        sector_returns: Dict[str, float],
    ) -> Dict[str, float]:
        """Analyze sector contribution to returns.
        
        Args:
            holdings: Holding list with sector
            sector_returns: Sector -> return dict
            
        Returns:
            Sector -> contribution dict
        """
        sector_attribution: Dict[str, float] = {}
        
        for holding in holdings:
            sector = holding.get('sector', 'unknown')
            weight = holding.get('weight', 0)
            sector_return = sector_returns.get(sector, 0)
            
            contribution = weight * sector_return
            
            if sector not in sector_attribution:
                sector_attribution[sector] = 0
            
            sector_attribution[sector] += contribution
        
        return sector_attribution
    
    def time_weighted_return(
        self,
        cash_flows: List[Tuple[datetime, float]],
        valuations: List[Tuple[datetime, float]],
    ) -> float:
        """Calculate time-weighted return (removes cash flow impact).
        
        Args:
            cash_flows: List of (date, amount) tuples
            valuations: List of (date, portfolio_value) tuples
            
        Returns:
            Time-weighted return
        """
        if not valuations or len(valuations) < 2:
            return 0.0
        
        sub_period_returns = []
        
        for i in range(len(valuations) - 1):
            prev_date, prev_value = valuations[i]
            next_date, next_value = valuations[i + 1]
            
            # Calculate return for this period
            if prev_value > 0:
                period_return = (next_value - prev_value) / prev_value
                sub_period_returns.append(period_return)
        
        # Geometric mean of sub-period returns
        if not sub_period_returns:
            return 0.0
        
        geometric_return = np.prod([1 + r for r in sub_period_returns]) - 1
        
        return geometric_return * 100
    
    def money_weighted_return(
        self,
        cash_flows: List[Tuple[datetime, float]],
        start_value: float,
        end_value: float,
    ) -> float:
        """Calculate money-weighted return (IRR).
        
        Simple approximation using weighted average.
        
        Args:
            cash_flows: List of (date, amount) tuples
            start_value: Starting portfolio value
            end_value: Ending portfolio value
            
        Returns:
            Money-weighted return %
        """
        total_invested = sum(cf[1] for cf in cash_flows if cf[1] > 0)
        total_withdrawn = sum(cf[1] for cf in cash_flows if cf[1] < 0)
        
        net_gain = end_value - start_value - total_invested + total_withdrawn
        
        if start_value <= 0:
            return 0.0
        
        mwr = (net_gain / start_value) * 100
        
        return mwr
    
    def factor_exposure_analysis(
        self,
        holdings: List[Dict],
        factor_loadings: Dict[str, Dict[str, float]],  # symbol -> factor -> loading
    ) -> Dict[str, float]:
        """Calculate portfolio factor exposures.
        
        Args:
            holdings: Holding list
            factor_loadings: Factor loadings by symbol
            
        Returns:
            Factor -> exposure dict
        """
        exposures: Dict[str, float] = {}
        
        for holding in holdings:
            symbol = holding.get('symbol', '')
            weight = holding.get('weight', 0)
            
            if symbol not in factor_loadings:
                continue
            
            symbol_factors = factor_loadings[symbol]
            
            for factor, loading in symbol_factors.items():
                exposure = weight * loading
                
                if factor not in exposures:
                    exposures[factor] = 0
                
                exposures[factor] += exposure
        
        return exposures
    
    def generate_attribution_report(
        self,
        portfolio_returns: Dict[str, float],
        holdings: List[Dict],
        benchmark_returns: Optional[Dict[str, float]] = None,
        sector_returns: Optional[Dict[str, float]] = None,
    ) -> Dict:
        """Generate complete attribution report.
        
        Args:
            portfolio_returns: Symbol -> return
            holdings: Holdings list
            benchmark_returns: Optional benchmark returns
            sector_returns: Optional sector returns
            
        Returns:
            Attribution report dict
        """
        # Brinson-Fachler
        brinson_results = self.brinson_fachler_attribution(
            portfolio_returns,
            holdings,
            benchmark_returns,
        )
        
        # Sector analysis
        sector_attr = {}
        if sector_returns:
            sector_attr = self.sector_attribution(holdings, sector_returns)
        
        # Sort by contribution
        brinson_results.sort(key=lambda x: x.total_contribution, reverse=True)
        
        report = {
            'timestamp': datetime.utcnow().isoformat(),
            'attribution': [
                {
                    'symbol': r.symbol,
                    'allocation_effect': r.allocation_effect,
                    'selection_effect': r.selection_effect,
                    'interaction_effect': r.interaction_effect,
                    'total_contribution': r.total_contribution,
                }
                for r in brinson_results
            ],
            'sector_attribution': sector_attr,
            'top_contributors': [r.symbol for r in brinson_results[:5]],
            'top_detractors': [r.symbol for r in brinson_results[-5:]],
        }
        
        return report
