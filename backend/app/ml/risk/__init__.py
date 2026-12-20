"""Risk Management Module.

Implements:
- Portfolio risk metrics (VaR, CVaR, volatility, beta, alpha)
- Drawdown management and limits
- Hedge optimization and strategy comparison
- Options pricing (Black-Scholes)

Point-in-Time Safe:
- Historical data only
- No forward estimates
- Explicit timestamp tracking
"""

from .risk_metrics import (
    RiskMetricsCalculator,
    RiskMetrics,
    DrawdownMetrics,
    CorrelationMatrix,
    VaRMethod,
)
from .drawdown_manager import (
    DrawdownManager,
    DrawdownEvent,
    DrawdownAlert,
)
from .hedge_optimizer import (
    HedgeOptimizer,
    HedgePosition,
    HedgeStrategy,
    OptionPrice,
    OptionType,
    BlackScholesCalculator,
)

__all__ = [
    # Risk Metrics
    'RiskMetricsCalculator',
    'RiskMetrics',
    'DrawdownMetrics',
    'CorrelationMatrix',
    'VaRMethod',
    # Drawdown Manager
    'DrawdownManager',
    'DrawdownEvent',
    'DrawdownAlert',
    # Hedge Optimizer
    'HedgeOptimizer',
    'HedgePosition',
    'HedgeStrategy',
    'OptionPrice',
    'OptionType',
    'BlackScholesCalculator',
]
