"""Hedge Optimizer - Calculate and optimize hedge positions.

Implements:
- Hedge position calculation
- Options pricing (Black-Scholes)
- Hedge cost analysis
- Partial hedge strategies
- Hedge effectiveness testing

Point-in-Time Safe:
- Use historical volatility only
- Explicit pricing timestamp
- No forward estimates
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.stats import norm

logger = logging.getLogger(__name__)


class OptionType(str, Enum):
    """Option type for hedging."""
    
    CALL = "call"
    PUT = "put"


class HedgeStrategy(str, Enum):
    """Hedging strategy types."""
    
    FULL_HEDGE = "full_hedge"  # 100% coverage
    PARTIAL_HEDGE = "partial_hedge"  # 50% coverage
    COLLAR = "collar"  # Buy put, sell call
    PUT_SPREAD = "put_spread"  # Buy put, sell lower put


@dataclass
class OptionPrice:
    """Option pricing result."""
    
    symbol: str
    option_type: OptionType
    strike: float
    expiration_days: int
    
    # Pricing
    underlying_price: float
    volatility: float
    risk_free_rate: float
    
    # Greeks
    price: float
    delta: float
    gamma: float
    theta: float
    vega: float
    
    # Intrinsic and time value
    intrinsic_value: float
    time_value: float
    
    calculated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class HedgePosition:
    """Hedge position specification."""
    
    symbol: str
    underlying_quantity: int
    underlying_price: float
    
    # Hedge details
    hedge_strategy: HedgeStrategy
    hedge_coverage: float  # 0.0 to 1.0
    
    # Options positions
    long_put_strike: Optional[float] = None
    short_call_strike: Optional[float] = None
    
    # Costs
    total_hedge_cost: float = 0.0
    cost_as_pct_of_notional: float = 0.0
    
    # Protection
    max_loss_protected: float = 0.0
    protection_pct: float = 0.0
    
    # Upside
    max_upside_capped_at: Optional[float] = None


class BlackScholesCalculator:
    """Black-Scholes option pricing."""
    
    @staticmethod
    def calculate_option_price(
        underlying_price: float,
        strike: float,
        years_to_expiration: float,
        risk_free_rate: float,
        volatility: float,
        option_type: OptionType = OptionType.PUT,
    ) -> Tuple[float, Dict[str, float]]:
        """Calculate option price and Greeks.
        
        Args:
            underlying_price: Current stock price
            strike: Strike price
            years_to_expiration: Time to expiration (years)
            risk_free_rate: Risk-free rate (annual)
            volatility: Volatility (annual)
            option_type: Call or put
            
        Returns:
            Tuple of (price, Greeks dict)
        """
        d1 = (np.log(underlying_price / strike) +
              (risk_free_rate + 0.5 * volatility**2) * years_to_expiration) / (
                  volatility * np.sqrt(years_to_expiration)
              )
        
        d2 = d1 - volatility * np.sqrt(years_to_expiration)
        
        if option_type == OptionType.CALL:
            price = (underlying_price * norm.cdf(d1) -
                    strike * np.exp(-risk_free_rate * years_to_expiration) * norm.cdf(d2))
            delta = norm.cdf(d1)
        else:  # PUT
            price = (strike * np.exp(-risk_free_rate * years_to_expiration) * norm.cdf(-d2) -
                    underlying_price * norm.cdf(-d1))
            delta = norm.cdf(d1) - 1
        
        # Greeks
        gamma = norm.pdf(d1) / (underlying_price * volatility * np.sqrt(years_to_expiration))
        
        vega = underlying_price * norm.pdf(d1) * np.sqrt(years_to_expiration) / 100
        
        if option_type == OptionType.CALL:
            theta = (-underlying_price * norm.pdf(d1) * volatility / (2 * np.sqrt(years_to_expiration)) -
                    risk_free_rate * strike * np.exp(-risk_free_rate * years_to_expiration) * norm.cdf(d2)) / 365
        else:  # PUT
            theta = (-underlying_price * norm.pdf(d1) * volatility / (2 * np.sqrt(years_to_expiration)) +
                    risk_free_rate * strike * np.exp(-risk_free_rate * years_to_expiration) * norm.cdf(-d2)) / 365
        
        greeks = {
            'delta': delta,
            'gamma': gamma,
            'vega': vega,
            'theta': theta,
        }
        
        return price, greeks


class HedgeOptimizer:
    """Optimize hedging strategies.
    
    Calculates:
    - Option prices (Black-Scholes)
    - Hedge positions
    - Cost analysis
    - Strategy comparison
    
    Example:
        >>> optimizer = HedgeOptimizer()
        >>> hedge = optimizer.calculate_put_hedge(
        ...     symbol='INFY',
        ...     quantity=1000,
        ...     current_price=1500,
        ...     protection_level=0.90,  # Protect to 90% of current
        ... )
    """
    
    def __init__(
        self,
        risk_free_rate: float = 0.02,
        volatility_lookback_days: int = 252,
    ):
        """Initialize hedge optimizer.
        
        Args:
            risk_free_rate: Annual risk-free rate
            volatility_lookback_days: Days for volatility calculation
        """
        self.logger = logger
        self.risk_free_rate = risk_free_rate
        self.volatility_lookback_days = volatility_lookback_days
    
    def calculate_put_hedge(
        self,
        symbol: str,
        quantity: int,
        current_price: float,
        historical_returns: np.ndarray,
        protection_level: float = 0.90,  # Protect to 90% of current price
        expiration_days: int = 30,
    ) -> HedgePosition:
        """Calculate put hedge position.
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            current_price: Current stock price
            historical_returns: Historical returns for volatility
            protection_level: Price level to protect (0.90 = 10% protection)
            expiration_days: Days to option expiration
            
        Returns:
            HedgePosition
        """
        # Calculate volatility
        volatility = np.std(historical_returns) * np.sqrt(252)
        
        # Strike price (at protection level)
        strike = current_price * protection_level
        
        # Price the put
        years = expiration_days / 365.0
        put_price, greeks = BlackScholesCalculator.calculate_option_price(
            underlying_price=current_price,
            strike=strike,
            years_to_expiration=years,
            risk_free_rate=self.risk_free_rate,
            volatility=volatility,
            option_type=OptionType.PUT,
        )
        
        # Total cost
        total_cost = put_price * quantity
        cost_pct = (total_cost / (current_price * quantity)) * 100
        
        # Protection
        notional = current_price * quantity
        max_loss = (current_price - strike) * quantity
        protection = max_loss / notional if notional > 0 else 0
        
        return HedgePosition(
            symbol=symbol,
            underlying_quantity=quantity,
            underlying_price=current_price,
            hedge_strategy=HedgeStrategy.FULL_HEDGE,
            hedge_coverage=1.0,
            long_put_strike=strike,
            total_hedge_cost=total_cost,
            cost_as_pct_of_notional=cost_pct,
            max_loss_protected=max_loss,
            protection_pct=protection * 100,
        )
    
    def calculate_collar_hedge(
        self,
        symbol: str,
        quantity: int,
        current_price: float,
        historical_returns: np.ndarray,
        protection_level: float = 0.90,
        cap_level: float = 1.05,
        expiration_days: int = 30,
    ) -> HedgePosition:
        """Calculate collar hedge (buy put, sell call).
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            current_price: Current stock price
            historical_returns: Historical returns for volatility
            protection_level: Price level to protect
            cap_level: Price level to cap upside
            expiration_days: Days to option expiration
            
        Returns:
            HedgePosition
        """
        volatility = np.std(historical_returns) * np.sqrt(252)
        years = expiration_days / 365.0
        
        # Put strike
        put_strike = current_price * protection_level
        
        # Call strike
        call_strike = current_price * cap_level
        
        # Price the put (long)
        put_price, _ = BlackScholesCalculator.calculate_option_price(
            underlying_price=current_price,
            strike=put_strike,
            years_to_expiration=years,
            risk_free_rate=self.risk_free_rate,
            volatility=volatility,
            option_type=OptionType.PUT,
        )
        
        # Price the call (short)
        call_price, _ = BlackScholesCalculator.calculate_option_price(
            underlying_price=current_price,
            strike=call_strike,
            years_to_expiration=years,
            risk_free_rate=self.risk_free_rate,
            volatility=volatility,
            option_type=OptionType.CALL,
        )
        
        # Net cost
        net_cost_per_share = put_price - call_price
        total_cost = net_cost_per_share * quantity
        cost_pct = (total_cost / (current_price * quantity)) * 100
        
        # Protection
        notional = current_price * quantity
        max_loss = (current_price - put_strike) * quantity
        protection = max_loss / notional if notional > 0 else 0
        
        return HedgePosition(
            symbol=symbol,
            underlying_quantity=quantity,
            underlying_price=current_price,
            hedge_strategy=HedgeStrategy.COLLAR,
            hedge_coverage=1.0,
            long_put_strike=put_strike,
            short_call_strike=call_strike,
            total_hedge_cost=total_cost,
            cost_as_pct_of_notional=cost_pct,
            max_loss_protected=max_loss,
            protection_pct=protection * 100,
            max_upside_capped_at=call_strike,
        )
    
    def calculate_partial_hedge(
        self,
        symbol: str,
        quantity: int,
        current_price: float,
        historical_returns: np.ndarray,
        hedge_ratio: float = 0.5,  # Hedge 50%
        protection_level: float = 0.90,
        expiration_days: int = 30,
    ) -> HedgePosition:
        """Calculate partial hedge (hedge fraction of position).
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            current_price: Current stock price
            historical_returns: Historical returns
            hedge_ratio: Fraction to hedge (0-1)
            protection_level: Price level to protect
            expiration_days: Days to expiration
            
        Returns:
            HedgePosition
        """
        # Hedge only portion of position
        hedged_quantity = int(quantity * hedge_ratio)
        
        # Calculate put hedge for hedged portion
        full_hedge = self.calculate_put_hedge(
            symbol=symbol,
            quantity=hedged_quantity,
            current_price=current_price,
            historical_returns=historical_returns,
            protection_level=protection_level,
            expiration_days=expiration_days,
        )
        
        full_hedge.hedge_strategy = HedgeStrategy.PARTIAL_HEDGE
        full_hedge.hedge_coverage = hedge_ratio
        full_hedge.underlying_quantity = quantity  # Original quantity
        
        return full_hedge
    
    def compare_strategies(
        self,
        symbol: str,
        quantity: int,
        current_price: float,
        historical_returns: np.ndarray,
        protection_level: float = 0.90,
        expiration_days: int = 30,
    ) -> Dict[str, HedgePosition]:
        """Compare different hedging strategies.
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            current_price: Current price
            historical_returns: Historical returns
            protection_level: Protection level
            expiration_days: Days to expiration
            
        Returns:
            Dict of strategy name -> HedgePosition
        """
        strategies = {}
        
        # Full put hedge
        strategies['full_put'] = self.calculate_put_hedge(
            symbol, quantity, current_price, historical_returns,
            protection_level, expiration_days,
        )
        
        # Collar
        strategies['collar'] = self.calculate_collar_hedge(
            symbol, quantity, current_price, historical_returns,
            protection_level, 1.05, expiration_days,
        )
        
        # Partial hedge (50%)
        strategies['partial_50'] = self.calculate_partial_hedge(
            symbol, quantity, current_price, historical_returns,
            0.5, protection_level, expiration_days,
        )
        
        # Partial hedge (25%)
        strategies['partial_25'] = self.calculate_partial_hedge(
            symbol, quantity, current_price, historical_returns,
            0.25, protection_level, expiration_days,
        )
        
        return strategies
