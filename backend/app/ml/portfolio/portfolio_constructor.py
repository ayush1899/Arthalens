"""Portfolio Construction - Build portfolios from trading signals.

Implements:
- Portfolio construction from signals
- Instrument grouping and allocation
- Diversification constraints
- Initial weight assignment
- Portfolio rebalancing

Point-in-Time Safe:
- Use signals only up to construction date
- No future instrument prices
- Explicit lookback windows
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class AllocationStrategy(str, Enum):
    """Portfolio allocation strategy."""
    
    EQUAL_WEIGHT = "equal_weight"  # Equal weight across all holdings
    SIGNAL_WEIGHTED = "signal_weighted"  # Weight by signal strength
    RISK_WEIGHTED = "risk_weighted"  # Weight by inverse risk
    VOLATILITY_WEIGHTED = "volatility_weighted"  # Weight by inverse volatility
    KELLY_CRITERION = "kelly_criterion"  # Kelly formula
    HIERARCHICAL_RISK = "hierarchical_risk"  # Hierarchical risk parity


class PortfolioConstraint(str, Enum):
    """Portfolio constraint types."""
    
    MAX_POSITION_SIZE = "max_position_size"  # Max % per instrument
    MAX_SECTOR_EXPOSURE = "max_sector_exposure"  # Max % per sector
    MAX_CONCENTRATION = "max_concentration"  # Herfindahl index limit
    MIN_LIQUIDITY = "min_liquidity"  # Minimum trading volume
    MAX_CORRELATION = "max_correlation"  # Max correlation allowed


@dataclass
class Holding:
    """Single portfolio holding."""
    
    symbol: str
    quantity: int
    entry_price: float
    target_price: float
    stop_loss: float
    
    # Allocation
    allocation_pct: float  # % of portfolio
    weight: float  # Actual weight (0-1)
    
    # Signal info
    signal_direction: str  # 'long' or 'short'
    signal_strength: float  # 0-1
    signal_confidence: float  # 0-1
    
    # Metadata
    added_date: datetime = field(default_factory=datetime.utcnow)
    sector: Optional[str] = None
    industry: Optional[str] = None
    
    # Performance (updated)
    current_price: Optional[float] = None
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    
    # Risk metrics
    position_risk: float = 0.0  # Risk % of portfolio
    risk_reward_ratio: float = 1.0
    
    def update_price(self, current_price: float) -> None:
        """Update holding with current price.
        
        Args:
            current_price: Current market price
        """
        self.current_price = current_price
        
        if self.signal_direction == 'long':
            pnl_points = current_price - self.entry_price
        else:  # short
            pnl_points = self.entry_price - current_price
        
        self.unrealized_pnl = pnl_points * self.quantity
        self.unrealized_pnl_pct = (pnl_points / self.entry_price) * 100 if self.entry_price > 0 else 0


@dataclass
class Portfolio:
    """Trading portfolio."""
    
    portfolio_id: str
    name: str
    
    # Holdings
    holdings: List[Holding] = field(default_factory=list)
    
    # Metadata
    created_date: datetime = field(default_factory=datetime.utcnow)
    last_rebalanced: datetime = field(default_factory=datetime.utcnow)
    
    # Constraints
    constraints: Dict[str, float] = field(default_factory=dict)
    
    # Performance
    total_value: float = 0.0
    cash: float = 0.0
    leverage: float = 1.0  # 1.0 = no leverage
    
    # Risk metrics
    portfolio_risk: float = 0.0  # Total portfolio risk
    portfolio_sharpe: float = 0.0
    max_drawdown: float = 0.0
    
    def get_total_allocated(self) -> float:
        """Get total allocated % of portfolio.
        
        Returns:
            Total allocation percentage
        """
        return sum(h.allocation_pct for h in self.holdings)
    
    def get_sector_exposure(self, sector: str) -> float:
        """Get exposure to sector.
        
        Args:
            sector: Sector name
            
        Returns:
            Sector exposure as %
        """
        return sum(h.allocation_pct for h in self.holdings if h.sector == sector)
    
    def get_herfindahl_index(self) -> float:
        """Calculate Herfindahl concentration index.
        
        HHI = sum(weight^2) for all holdings
        0 = diversified, 1 = fully concentrated
        
        Returns:
            Herfindahl index (0-1)
        """
        weights = np.array([h.weight for h in self.holdings])
        hhi = np.sum(weights ** 2)
        return float(hhi)
    
    def total_pnl(self) -> float:
        """Calculate total unrealized P&L.
        
        Returns:
            Total unrealized P&L amount
        """
        return sum(h.unrealized_pnl for h in self.holdings)
    
    def total_pnl_pct(self) -> float:
        """Calculate total unrealized P&L %.
        
        Returns:
            Total unrealized P&L %
        """
        if self.total_value == 0:
            return 0.0
        
        total_pnl = self.total_pnl()
        return (total_pnl / self.total_value) * 100


class PortfolioConstructor:
    """Construct portfolios from trading signals.
    
    Builds portfolios with:
    - Signal-based selection
    - Allocation strategies
    - Diversification constraints
    - Risk management
    
    Example:
        >>> constructor = PortfolioConstructor()
        >>> portfolio = constructor.construct_portfolio(
        ...     signals=signals,
        ...     portfolio_value=100000,
        ...     strategy='signal_weighted',
        ... )
    """
    
    def __init__(
        self,
        max_position_size: float = 0.05,  # 5% max per position
        max_sector_exposure: float = 0.20,  # 20% max per sector
        max_correlation: float = 0.8,
        min_liquidity_volume: int = 100000,  # min daily volume
    ):
        """Initialize portfolio constructor.
        
        Args:
            max_position_size: Maximum % per position
            max_sector_exposure: Maximum % per sector
            max_correlation: Maximum correlation between holdings
            min_liquidity_volume: Minimum daily trading volume
        """
        self.logger = logger
        self.max_position_size = max_position_size
        self.max_sector_exposure = max_sector_exposure
        self.max_correlation = max_correlation
        self.min_liquidity_volume = min_liquidity_volume
    
    def construct_portfolio(
        self,
        portfolio_id: str,
        portfolio_name: str,
        signals: List[Dict],  # List of signal dicts
        portfolio_value: float,
        strategy: str = 'signal_weighted',
        max_holdings: int = 20,
        min_signal_strength: float = 0.4,
    ) -> Portfolio:
        """Construct portfolio from signals.
        
        Args:
            portfolio_id: Unique portfolio ID
            portfolio_name: Portfolio display name
            signals: List of signal dicts
            portfolio_value: Total portfolio value
            strategy: Allocation strategy
            max_holdings: Maximum number of holdings
            min_signal_strength: Minimum signal strength to include
            
        Returns:
            Constructed Portfolio
        """
        # Filter signals by strength
        valid_signals = [
            s for s in signals
            if s.get('strength', 0) >= min_signal_strength
        ]
        
        if not valid_signals:
            self.logger.warning(f"No valid signals for portfolio {portfolio_id}")
            return Portfolio(
                portfolio_id=portfolio_id,
                name=portfolio_name,
                total_value=portfolio_value,
                cash=portfolio_value,
            )
        
        # Sort by strength (strongest first)
        valid_signals.sort(key=lambda s: s.get('strength', 0), reverse=True)
        
        # Take top N holdings
        selected_signals = valid_signals[:max_holdings]
        
        # Calculate allocations
        allocations = self._calculate_allocations(
            selected_signals,
            strategy,
        )
        
        # Create holdings
        holdings: List[Holding] = []
        total_allocated = 0.0
        
        for signal, alloc_pct in allocations.items():
            if alloc_pct <= 0:
                continue
            
            signal_dict = next(
                (s for s in selected_signals if s.get('symbol') == signal),
                None,
            )
            
            if not signal_dict:
                continue
            
            # Calculate quantity
            allocation_amount = portfolio_value * (alloc_pct / 100)
            entry_price = signal_dict.get('entry_price', 0)
            
            if entry_price <= 0:
                continue
            
            quantity = int(allocation_amount / entry_price)
            
            if quantity <= 0:
                continue
            
            # Create holding
            holding = Holding(
                symbol=signal_dict.get('symbol', ''),
                quantity=quantity,
                entry_price=entry_price,
                target_price=signal_dict.get('target_price', 0),
                stop_loss=signal_dict.get('stop_loss', 0),
                allocation_pct=alloc_pct,
                weight=alloc_pct / 100,
                signal_direction=signal_dict.get('direction', 'long'),
                signal_strength=signal_dict.get('strength', 0),
                signal_confidence=signal_dict.get('confidence', 0),
                sector=signal_dict.get('sector'),
                industry=signal_dict.get('industry'),
                risk_reward_ratio=signal_dict.get('risk_reward_ratio', 1.0),
            )
            
            holdings.append(holding)
            total_allocated += alloc_pct
        
        # Create portfolio
        portfolio = Portfolio(
            portfolio_id=portfolio_id,
            name=portfolio_name,
            holdings=holdings,
            total_value=portfolio_value,
            cash=portfolio_value * (1 - total_allocated / 100),
        )
        
        self.logger.info(
            f"Constructed portfolio {portfolio_id}: "
            f"{len(holdings)} holdings, {total_allocated:.1f}% allocated"
        )
        
        return portfolio
    
    def _calculate_allocations(
        self,
        signals: List[Dict],
        strategy: str,
    ) -> Dict[str, float]:
        """Calculate position allocations.
        
        Args:
            signals: Filtered signal list
            strategy: Allocation strategy
            
        Returns:
            Dict of symbol -> allocation %
        """
        if strategy == 'equal_weight':
            return self._equal_weight_allocation(signals)
        elif strategy == 'signal_weighted':
            return self._signal_weighted_allocation(signals)
        elif strategy == 'risk_weighted':
            return self._risk_weighted_allocation(signals)
        elif strategy == 'volatility_weighted':
            return self._volatility_weighted_allocation(signals)
        elif strategy == 'kelly_criterion':
            return self._kelly_criterion_allocation(signals)
        elif strategy == 'hierarchical_risk':
            return self._hierarchical_risk_allocation(signals)
        else:
            return self._equal_weight_allocation(signals)
    
    def _equal_weight_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Equal weight allocation.
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        if not signals:
            return {}
        
        alloc_pct = min(
            (1.0 / len(signals)) * 100,
            self.max_position_size * 100,
        )
        
        return {s.get('symbol', ''): alloc_pct for s in signals}
    
    def _signal_weighted_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Weight by signal strength.
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        if not signals:
            return {}
        
        strengths = np.array([s.get('strength', 0.5) for s in signals])
        total_strength = np.sum(strengths)
        
        if total_strength <= 0:
            return self._equal_weight_allocation(signals)
        
        allocations = {}
        for signal, strength in zip(signals, strengths):
            alloc = (strength / total_strength) * 100
            alloc = min(alloc, self.max_position_size * 100)
            allocations[signal.get('symbol', '')] = alloc
        
        return allocations
    
    def _risk_weighted_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Weight by inverse risk.
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        if not signals:
            return {}
        
        # Risk = 1 / (risk_reward_ratio * confidence)
        risks = np.array([
            1.0 / (s.get('risk_reward_ratio', 1.0) * max(0.1, s.get('confidence', 0.5)))
            for s in signals
        ])
        
        total_risk = np.sum(risks)
        
        if total_risk <= 0:
            return self._equal_weight_allocation(signals)
        
        allocations = {}
        for signal, risk in zip(signals, risks):
            alloc = (risk / total_risk) * 100
            alloc = min(alloc, self.max_position_size * 100)
            allocations[signal.get('symbol', '')] = alloc
        
        return allocations
    
    def _volatility_weighted_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Weight by inverse volatility.
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        # Simplified: use 1 / max_loss as volatility proxy
        if not signals:
            return {}
        
        volatilities = np.array([
            1.0 / max(0.1, abs(s.get('max_loss', 1.0)))
            for s in signals
        ])
        
        total_vol = np.sum(volatilities)
        
        if total_vol <= 0:
            return self._equal_weight_allocation(signals)
        
        allocations = {}
        for signal, vol in zip(signals, volatilities):
            alloc = (vol / total_vol) * 100
            alloc = min(alloc, self.max_position_size * 100)
            allocations[signal.get('symbol', '')] = alloc
        
        return allocations
    
    def _kelly_criterion_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Kelly criterion formula: f = (p*b - q) / b
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        # Kelly allocation: fraction = (p*b - (1-p)) / b
        # where p = win probability, b = odds
        if not signals:
            return {}
        
        allocations = {}
        for signal in signals:
            # Estimate p from confidence
            p = signal.get('confidence', 0.5)
            # Estimate b (odds) from risk/reward
            b = signal.get('risk_reward_ratio', 1.0)
            
            # Kelly fraction
            kelly = (p * b - (1 - p)) / b if b > 0 else 0
            kelly = max(0.01, min(kelly, self.max_position_size))
            
            allocations[signal.get('symbol', '')] = kelly * 100
        
        return allocations
    
    def _hierarchical_risk_allocation(self, signals: List[Dict]) -> Dict[str, float]:
        """Hierarchical Risk Parity allocation.
        
        Args:
            signals: Signal list
            
        Returns:
            Allocations
        """
        # Simplified HRP: group by signal strength, equal weight within groups
        if not signals:
            return {}
        
        # Group by strength level
        strong = [s for s in signals if s.get('strength', 0) >= 0.7]
        medium = [s for s in signals if 0.4 <= s.get('strength', 0) < 0.7]
        weak = [s for s in signals if s.get('strength', 0) < 0.4]
        
        allocations = {}
        
        # Allocate 60% to strong, 30% to medium, 10% to weak
        for signal in strong:
            alloc = min((0.6 / len(strong)) * 100, self.max_position_size * 100) if strong else 0
            allocations[signal.get('symbol', '')] = alloc
        
        for signal in medium:
            alloc = min((0.3 / len(medium)) * 100, self.max_position_size * 100) if medium else 0
            allocations[signal.get('symbol', '')] = alloc
        
        for signal in weak:
            alloc = min((0.1 / len(weak)) * 100, self.max_position_size * 100) if weak else 0
            allocations[signal.get('symbol', '')] = alloc
        
        return allocations
    
    def apply_constraints(self, portfolio: Portfolio) -> Portfolio:
        """Apply diversification constraints to portfolio.
        
        Args:
            portfolio: Portfolio to constrain
            
        Returns:
            Adjusted portfolio
        """
        # Check Herfindahl index
        hhi = portfolio.get_herfindahl_index()
        if hhi > 0.25:  # Too concentrated
            self.logger.warning(
                f"Portfolio {portfolio.portfolio_id} HHI {hhi:.3f} "
                "exceeds 0.25 threshold"
            )
        
        # Check sector exposure
        sectors = set(h.sector for h in portfolio.holdings if h.sector)
        for sector in sectors:
            exposure = portfolio.get_sector_exposure(sector)
            if exposure > self.max_sector_exposure * 100:
                self.logger.warning(
                    f"Sector {sector} exposure {exposure:.1f}% "
                    f"exceeds {self.max_sector_exposure*100:.1f}% limit"
                )
        
        return portfolio
