"""Risk Assessment - Evaluate risk metrics for trading signals.

Implements:
- Position sizing
- Drawdown calculation
- Maximum adverse excursion (MAE)
- Profit factor analysis
- Signal timing analysis
- Cost impact calculation

Point-in-Time Safe:
- Use only closed prices for calculations
- No future information in assessments
- Explicit lookback windows
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class RiskLevel(str, Enum):
    """Risk level classification."""
    
    VERY_LOW = "very_low"  # 0-2% risk
    LOW = "low"  # 2-5% risk
    MODERATE = "moderate"  # 5-10% risk
    HIGH = "high"  # 10-20% risk
    VERY_HIGH = "very_high"  # >20% risk


@dataclass
class RiskMetrics:
    """Complete risk assessment."""
    
    symbol: str
    signal_direction: str  # 'long' or 'short'
    
    # Price levels
    entry_price: float
    target_price: float
    stop_loss: float
    
    # Risk metrics
    risk_amount: float  # Absolute risk in points
    reward_amount: float  # Absolute reward in points
    risk_reward_ratio: float
    
    # Percentage metrics
    risk_percent: float  # Risk as % of entry
    reward_percent: float  # Reward as % of entry
    
    # Position sizing
    position_size_percent: float  # Suggested % of portfolio
    max_position_size_percent: float  # Max allowable
    
    # Risk level
    risk_level: RiskLevel
    
    # Warnings
    warnings: List[str]
    
    calculated_at: datetime


@dataclass
class DrawdownAnalysis:
    """Drawdown analysis for a signal."""
    
    symbol: str
    
    # Price history (last N bars)
    prices: List[float]
    
    # For this signal if it were taken
    entry_price: float
    entry_index: int  # Where signal entered
    
    # Maximum adverse excursion
    mae_points: float
    mae_percent: float
    
    # Maximum favorable excursion
    mfe_points: float
    mfe_percent: float
    
    # Drawdown from entry
    max_drawdown_percent: float
    
    # Volatility
    volatility_percent: float


@dataclass
class CostAnalysis:
    """Cost impact analysis."""
    
    symbol: str
    entry_price: float
    target_price: float
    
    # Cost components
    brokerage_percent: float = 0.0003  # 0.03% per trade
    stt_percent: float = 0.001  # STT
    exchange_fee_percent: float = 0.0001
    slippage_percent: float = 0.0005
    
    # Totals
    total_costs_percent: float = 0.0
    total_costs_points: float = 0.0
    
    # Net impact
    net_return_percent: float = 0.0
    cost_impact_on_return: float = 0.0  # How much of return goes to costs
    
    breakeven_return_required: float = 0.0  # Min return needed


class RiskAssessmentEngine:
    """Assess risk for trading signals.
    
    Calculates:
    - Risk/reward ratios
    - Position sizing
    - Drawdown exposure
    - Cost impact
    - Signal timing quality
    
    Example:
        >>> engine = RiskAssessmentEngine()
        >>> metrics = engine.assess_signal(
        ...     symbol='INFY',
        ...     direction='long',
        ...     entry=1500,
        ...     target=1650,
        ...     stop=1450,
        ... )
    """
    
    def __init__(
        self,
        max_risk_per_trade: float = 2.0,  # % of portfolio
        min_risk_reward: float = 1.5,
        brokerage_percent: float = 0.0003,
        stt_percent: float = 0.001,
    ):
        """Initialize risk assessment engine.
        
        Args:
            max_risk_per_trade: Maximum risk per trade as % of portfolio
            min_risk_reward: Minimum acceptable risk/reward ratio
            brokerage_percent: Brokerage fee as % of trade
            stt_percent: STT as % of trade
        """
        self.logger = logger
        self.max_risk_per_trade = max_risk_per_trade
        self.min_risk_reward = min_risk_reward
        self.brokerage_percent = brokerage_percent
        self.stt_percent = stt_percent
    
    def assess_signal(
        self,
        symbol: str,
        direction: str,  # 'long' or 'short'
        entry_price: float,
        target_price: float,
        stop_loss: float,
        portfolio_value: float = 100000.0,
    ) -> RiskMetrics:
        """Assess risk for a signal.
        
        Args:
            symbol: Stock symbol
            direction: 'long' or 'short'
            entry_price: Entry price
            target_price: Target price
            stop_loss: Stop loss price
            portfolio_value: Total portfolio value
            
        Returns:
            RiskMetrics
        """
        # Calculate price levels
        risk_amount = abs(entry_price - stop_loss)
        reward_amount = abs(target_price - entry_price)
        
        risk_reward_ratio = reward_amount / risk_amount if risk_amount > 0 else 0
        
        # Percentage metrics
        risk_percent = (risk_amount / entry_price) * 100
        reward_percent = (reward_amount / entry_price) * 100
        
        # Position sizing
        position_size = self._calculate_position_size(
            risk_amount,
            portfolio_value,
        )
        position_size_percent = (position_size / portfolio_value) * 100
        max_position_size_percent = self._calculate_max_position_size(
            risk_amount,
            portfolio_value,
        )
        
        # Risk level
        risk_level = self._classify_risk(risk_percent)
        
        # Warnings
        warnings = self._generate_warnings(
            risk_reward_ratio,
            risk_percent,
            reward_percent,
            position_size_percent,
        )
        
        metrics = RiskMetrics(
            symbol=symbol,
            signal_direction=direction,
            entry_price=entry_price,
            target_price=target_price,
            stop_loss=stop_loss,
            risk_amount=risk_amount,
            reward_amount=reward_amount,
            risk_reward_ratio=risk_reward_ratio,
            risk_percent=risk_percent,
            reward_percent=reward_percent,
            position_size_percent=position_size_percent,
            max_position_size_percent=max_position_size_percent,
            risk_level=risk_level,
            warnings=warnings,
            calculated_at=datetime.utcnow(),
        )
        
        self.logger.info(
            f"Risk assessment: {symbol} {direction} "
            f"risk_reward={risk_reward_ratio:.2f} "
            f"risk_level={risk_level.value}"
        )
        
        return metrics
    
    def _calculate_position_size(
        self,
        risk_amount: float,
        portfolio_value: float,
    ) -> float:
        """Calculate position size based on risk.
        
        Args:
            risk_amount: Risk in points per share
            portfolio_value: Total portfolio value
            
        Returns:
            Position size (number of shares)
        """
        max_risk_dollars = portfolio_value * (self.max_risk_per_trade / 100)
        position_size = max_risk_dollars / risk_amount if risk_amount > 0 else 0
        
        return position_size
    
    def _calculate_max_position_size(
        self,
        risk_amount: float,
        portfolio_value: float,
    ) -> float:
        """Calculate maximum position size (1% risk max).
        
        Args:
            risk_amount: Risk in points per share
            portfolio_value: Total portfolio value
            
        Returns:
            Max position size as % of portfolio
        """
        max_risk_dollars = portfolio_value * 0.01  # 1% max
        max_position_value = max_risk_dollars * (100 / (risk_amount / 100))
        max_position_percent = (max_position_value / portfolio_value) * 100
        
        return min(10.0, max_position_percent)  # Cap at 10%
    
    def _classify_risk(self, risk_percent: float) -> RiskLevel:
        """Classify risk level based on percentage.
        
        Args:
            risk_percent: Risk as % of entry price
            
        Returns:
            RiskLevel
        """
        if risk_percent <= 2.0:
            return RiskLevel.VERY_LOW
        elif risk_percent <= 5.0:
            return RiskLevel.LOW
        elif risk_percent <= 10.0:
            return RiskLevel.MODERATE
        elif risk_percent <= 20.0:
            return RiskLevel.HIGH
        else:
            return RiskLevel.VERY_HIGH
    
    def _generate_warnings(
        self,
        risk_reward: float,
        risk_pct: float,
        reward_pct: float,
        position_pct: float,
    ) -> List[str]:
        """Generate risk warnings.
        
        Args:
            risk_reward: Risk/reward ratio
            risk_pct: Risk as percentage
            reward_pct: Reward as percentage
            position_pct: Position size as percentage
            
        Returns:
            List of warnings
        """
        warnings = []
        
        if risk_reward < self.min_risk_reward:
            warnings.append(
                f"Risk/reward ratio {risk_reward:.2f} "
                f"below minimum {self.min_risk_reward}"
            )
        
        if risk_pct > 20.0:
            warnings.append(f"High risk: {risk_pct:.2f}% of entry")
        
        if position_pct > 5.0:
            warnings.append(f"Large position: {position_pct:.2f}% of portfolio")
        
        if reward_pct < risk_pct * 1.5:
            warnings.append(
                f"Reward {reward_pct:.2f}% < "
                f"1.5x risk {risk_pct * 1.5:.2f}%"
            )
        
        return warnings


class DrawdownAssessment:
    """Assess drawdown exposure for a signal."""
    
    @staticmethod
    def analyze_drawdown(
        symbol: str,
        prices: List[float],
        entry_index: int,
        direction: str = 'long',
    ) -> DrawdownAnalysis:
        """Analyze drawdown from signal entry point.
        
        Args:
            symbol: Stock symbol
            prices: List of prices (closed data only)
            entry_index: Index where signal entered
            direction: 'long' or 'short'
            
        Returns:
            DrawdownAnalysis
        """
        if entry_index >= len(prices) or entry_index < 0:
            raise ValueError("Invalid entry index")
        
        entry_price = prices[entry_index]
        
        # Look at prices after entry
        post_entry_prices = prices[entry_index + 1:]
        
        if not post_entry_prices:
            return DrawdownAnalysis(
                symbol=symbol,
                prices=prices,
                entry_price=entry_price,
                entry_index=entry_index,
                mae_points=0.0,
                mae_percent=0.0,
                mfe_points=0.0,
                mfe_percent=0.0,
                max_drawdown_percent=0.0,
                volatility_percent=0.0,
            )
        
        # Maximum adverse excursion (worst price against position)
        if direction == 'long':
            worst_price = min(post_entry_prices)
            best_price = max(post_entry_prices)
        else:  # short
            worst_price = max(post_entry_prices)
            best_price = min(post_entry_prices)
        
        mae_points = abs(worst_price - entry_price)
        mae_percent = (mae_points / entry_price) * 100
        
        # Maximum favorable excursion (best price with position)
        mfe_points = abs(best_price - entry_price)
        mfe_percent = (mfe_points / entry_price) * 100
        
        # Drawdown from entry
        if direction == 'long':
            drawdown_pct = ((worst_price - entry_price) / entry_price) * 100
        else:
            drawdown_pct = ((entry_price - worst_price) / entry_price) * 100
        
        # Volatility (std dev of returns)
        returns = np.diff(post_entry_prices) / post_entry_prices[:-1] * 100
        volatility = np.std(returns)
        
        analysis = DrawdownAnalysis(
            symbol=symbol,
            prices=prices,
            entry_price=entry_price,
            entry_index=entry_index,
            mae_points=mae_points,
            mae_percent=mae_percent,
            mfe_points=mfe_points,
            mfe_percent=mfe_percent,
            max_drawdown_percent=drawdown_pct,
            volatility_percent=volatility,
        )
        
        return analysis


class CostAssessment:
    """Assess trading costs impact."""
    
    @staticmethod
    def analyze_costs(
        symbol: str,
        entry_price: float,
        target_price: float,
        brokerage_pct: float = 0.0003,
        stt_pct: float = 0.001,
        exchange_fee_pct: float = 0.0001,
        slippage_pct: float = 0.0005,
    ) -> CostAnalysis:
        """Analyze cost impact on a trade.
        
        Args:
            symbol: Stock symbol
            entry_price: Entry price
            target_price: Target price
            brokerage_pct: Brokerage as % of trade value
            stt_pct: STT as % of trade value
            exchange_fee_pct: Exchange fee as %
            slippage_pct: Slippage as %
            
        Returns:
            CostAnalysis
        """
        # Costs are paid on entry and exit
        total_costs_pct = (
            (brokerage_pct * 2) +  # Entry and exit
            (stt_pct * 2) +  # On both sides
            (exchange_fee_pct * 2) +
            (slippage_pct * 2)  # Entry and exit slippage
        )
        
        # Points
        total_costs_points = entry_price * total_costs_pct
        
        # Return without costs
        gross_return_pct = ((target_price - entry_price) / entry_price) * 100
        gross_return_points = target_price - entry_price
        
        # Net return
        net_return_points = gross_return_points - total_costs_points
        net_return_pct = (net_return_points / entry_price) * 100
        
        # Cost impact on return
        cost_impact = (total_costs_points / gross_return_points * 100) if gross_return_points != 0 else 0
        
        # Breakeven return needed
        breakeven_return_pct = total_costs_pct * 100
        
        analysis = CostAnalysis(
            symbol=symbol,
            entry_price=entry_price,
            target_price=target_price,
            brokerage_percent=brokerage_pct,
            stt_percent=stt_pct,
            exchange_fee_percent=exchange_fee_pct,
            slippage_percent=slippage_pct,
            total_costs_percent=total_costs_pct,
            total_costs_points=total_costs_points,
            net_return_percent=net_return_pct,
            cost_impact_on_return=cost_impact,
            breakeven_return_required=breakeven_return_pct,
        )
        
        return analysis
