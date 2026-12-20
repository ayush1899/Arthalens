"""Portfolio Management Module.

Implements:
- Portfolio construction from signals
- Position tracking and management
- Rebalancing rules and automation
- Performance attribution analysis

Point-in-Time Safe:
- Track positions at exact timestamps
- Use closed prices only
- Maintain complete history
"""

from .portfolio_constructor import (
    AllocationStrategy,
    Holding,
    Portfolio,
    PortfolioConstructor,
    PortfolioConstraint,
)
from .position_tracker import (
    Position,
    PositionStatus,
    PositionTracker,
    PricePoint,
    Trade,
    TradeType,
)
from .rebalancer import (
    PortfolioRebalancer,
    RebalancingAction,
    RebalancingEvent,
    RebalancingTrigger,
)
from .attribution import (
    AttributionAnalyzer,
    AttributionResult,
    SignalContribution,
)

__all__ = [
    # Constructor
    'AllocationStrategy',
    'Holding',
    'Portfolio',
    'PortfolioConstructor',
    'PortfolioConstraint',
    # Position Tracker
    'Position',
    'PositionStatus',
    'PositionTracker',
    'PricePoint',
    'Trade',
    'TradeType',
    # Rebalancer
    'PortfolioRebalancer',
    'RebalancingAction',
    'RebalancingEvent',
    'RebalancingTrigger',
    # Attribution
    'AttributionAnalyzer',
    'AttributionResult',
    'SignalContribution',
]
