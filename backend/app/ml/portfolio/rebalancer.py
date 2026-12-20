"""Portfolio Rebalancing - Manage portfolio drift and rebalancing.

Implements:
- Portfolio drift detection
- Rebalancing rules and triggers
- Automated rebalancing
- Manual rebalancing
- Rebalancing history

Point-in-Time Safe:
- Track rebalancing at exact timestamps
- Use closed prices only
- Maintain complete history
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class RebalancingTrigger(str, Enum):
    """Rebalancing trigger types."""
    
    DRIFT = "drift"  # Weight drift threshold exceeded
    TIME = "time"  # Time-based rebalancing
    SIGNAL = "signal"  # New signal generated
    MANUAL = "manual"  # Manual rebalancing
    THRESHOLD = "threshold"  # Specific threshold crossed


@dataclass
class RebalancingAction:
    """Single rebalancing action."""
    
    symbol: str
    action: str  # 'buy', 'sell', 'reduce', 'add'
    quantity: int
    target_price: float
    current_weight: float  # Current allocation %
    target_weight: float  # Target allocation %


@dataclass
class RebalancingEvent:
    """Record of rebalancing event."""
    
    event_id: str
    timestamp: datetime
    trigger: RebalancingTrigger
    
    # Before rebalancing
    portfolio_value_before: float
    drift_metrics: Dict[str, float]  # Current vs target weights
    
    # Rebalancing actions
    actions: List[RebalancingAction]
    
    # After rebalancing
    portfolio_value_after: float
    costs: float  # Transaction costs
    
    reason: str


class PortfolioRebalancer:
    """Manage portfolio rebalancing.
    
    Features:
    - Track portfolio drift
    - Detect rebalancing triggers
    - Generate rebalancing actions
    - Automated & manual rebalancing
    
    Example:
        >>> rebalancer = PortfolioRebalancer(drift_threshold=0.05)
        >>> drift = rebalancer.detect_drift(portfolio)
        >>> if drift:
        ...     actions = rebalancer.generate_rebalancing_actions(portfolio)
    """
    
    def __init__(
        self,
        drift_threshold: float = 0.05,  # 5% drift triggers rebalance
        min_rebalance_days: int = 30,  # Minimum days between rebalances
        max_position_change: float = 0.02,  # 2% max change per rebalance
    ):
        """Initialize rebalancer.
        
        Args:
            drift_threshold: Weight drift threshold (5% = 0.05)
            min_rebalance_days: Minimum days between rebalances
            max_position_change: Max position change per action
        """
        self.logger = logger
        self.drift_threshold = drift_threshold
        self.min_rebalance_days = min_rebalance_days
        self.max_position_change = max_position_change
        
        # Rebalancing history
        self.rebalancing_history: List[RebalancingEvent] = []
        self.last_rebalance: Optional[datetime] = None
    
    def detect_drift(self, portfolio: Dict) -> bool:
        """Detect if portfolio has drifted from target.
        
        Args:
            portfolio: Portfolio with current weights and targets
            
        Returns:
            True if drift exceeds threshold
        """
        holdings = portfolio.get('holdings', [])
        
        if not holdings:
            return False
        
        # Calculate max drift
        max_drift = 0.0
        for holding in holdings:
            current_weight = holding.get('current_weight', 0)
            target_weight = holding.get('target_weight', 0)
            drift = abs(current_weight - target_weight)
            max_drift = max(max_drift, drift)
        
        return max_drift > self.drift_threshold
    
    def calculate_drift_metrics(self, portfolio: Dict) -> Dict[str, float]:
        """Calculate detailed drift metrics.
        
        Args:
            portfolio: Portfolio with holdings
            
        Returns:
            Dict with drift metrics per holding
        """
        holdings = portfolio.get('holdings', [])
        
        drift_metrics = {}
        total_drift = 0.0
        
        for holding in holdings:
            symbol = holding.get('symbol', '')
            current = holding.get('current_weight', 0)
            target = holding.get('target_weight', 0)
            drift = current - target
            
            drift_metrics[symbol] = drift
            total_drift += abs(drift)
        
        drift_metrics['total_drift'] = total_drift
        drift_metrics['avg_drift'] = total_drift / len(holdings) if holdings else 0
        
        return drift_metrics
    
    def should_rebalance(
        self,
        portfolio: Dict,
        force: bool = False,
    ) -> Tuple[bool, RebalancingTrigger]:
        """Determine if portfolio should be rebalanced.
        
        Args:
            portfolio: Portfolio to check
            force: Force rebalancing regardless of time
            
        Returns:
            Tuple of (should_rebalance, trigger)
        """
        # Check drift
        if self.detect_drift(portfolio):
            return True, RebalancingTrigger.DRIFT
        
        # Check time-based rebalancing
        if not force and self.last_rebalance:
            days_since = (datetime.utcnow() - self.last_rebalance).days
            if days_since >= self.min_rebalance_days:
                return True, RebalancingTrigger.TIME
        
        return False, RebalancingTrigger.DRIFT
    
    def generate_rebalancing_actions(
        self,
        portfolio: Dict,
    ) -> List[RebalancingAction]:
        """Generate rebalancing actions.
        
        Args:
            portfolio: Portfolio to rebalance
            
        Returns:
            List of rebalancing actions
        """
        holdings = portfolio.get('holdings', [])
        total_value = portfolio.get('total_value', 0)
        
        if not holdings or total_value <= 0:
            return []
        
        actions: List[RebalancingAction] = []
        
        for holding in holdings:
            symbol = holding.get('symbol', '')
            current_weight = holding.get('current_weight', 0)
            target_weight = holding.get('target_weight', 0)
            current_price = holding.get('current_price', 0)
            
            if current_price <= 0:
                continue
            
            drift = current_weight - target_weight
            
            # Only rebalance if drift is significant
            if abs(drift) < 0.01:  # Less than 1%
                continue
            
            # Cap position change
            drift = max(-self.max_position_change, min(self.max_position_change, drift))
            
            # Calculate shares to adjust
            value_change = drift * total_value
            share_change = int(value_change / current_price)
            
            if share_change == 0:
                continue
            
            # Determine action
            if share_change > 0:
                action = 'buy'
            else:
                action = 'sell'
                share_change = abs(share_change)
            
            # Create action
            rebalancing_action = RebalancingAction(
                symbol=symbol,
                action=action,
                quantity=share_change,
                target_price=current_price,
                current_weight=current_weight,
                target_weight=target_weight,
            )
            
            actions.append(rebalancing_action)
        
        return actions
    
    def execute_rebalancing(
        self,
        portfolio: Dict,
        actions: List[RebalancingAction],
        reason: str = "Drift rebalancing",
    ) -> RebalancingEvent:
        """Execute rebalancing and record event.
        
        Args:
            portfolio: Portfolio being rebalanced
            actions: Rebalancing actions
            reason: Reason for rebalancing
            
        Returns:
            RebalancingEvent
        """
        # Calculate costs
        transaction_cost_pct = 0.002  # 0.2% per transaction
        total_cost = sum(
            a.quantity * a.target_price * transaction_cost_pct
            for a in actions
        )
        
        # Create event
        event = RebalancingEvent(
            event_id=f"rebal_{len(self.rebalancing_history)+1}",
            timestamp=datetime.utcnow(),
            trigger=RebalancingTrigger.DRIFT,
            portfolio_value_before=portfolio.get('total_value', 0),
            drift_metrics=self.calculate_drift_metrics(portfolio),
            actions=actions,
            portfolio_value_after=portfolio.get('total_value', 0) - total_cost,
            costs=total_cost,
            reason=reason,
        )
        
        # Record event
        self.rebalancing_history.append(event)
        self.last_rebalance = event.timestamp
        
        self.logger.info(
            f"Executed rebalancing: {len(actions)} actions, "
            f"cost={total_cost:.2f}"
        )
        
        return event
    
    def get_rebalancing_history(
        self,
        days: int = 90,
    ) -> List[RebalancingEvent]:
        """Get rebalancing history.
        
        Args:
            days: Days of history to retrieve
            
        Returns:
            List of rebalancing events
        """
        cutoff = datetime.utcnow() - timedelta(days=days)
        
        return [e for e in self.rebalancing_history if e.timestamp >= cutoff]
    
    def calculate_rebalancing_frequency(
        self,
        days: int = 90,
    ) -> float:
        """Calculate rebalancing frequency (times per 90 days).
        
        Args:
            days: Period to analyze
            
        Returns:
            Rebalancing frequency
        """
        history = self.get_rebalancing_history(days)
        return len(history) / (days / 90.0) if days > 0 else 0
    
    def calculate_rebalancing_costs(
        self,
        days: int = 90,
    ) -> float:
        """Calculate total rebalancing costs.
        
        Args:
            days: Period to analyze
            
        Returns:
            Total costs
        """
        history = self.get_rebalancing_history(days)
        return sum(e.costs for e in history)
    
    def suggest_new_allocations(
        self,
        portfolio: Dict,
        new_signals: List[Dict],
    ) -> Dict[str, float]:
        """Suggest new allocations based on new signals.
        
        Args:
            portfolio: Current portfolio
            new_signals: New trading signals
            
        Returns:
            Suggested allocations
        """
        # Get current holdings
        current_holdings = {h['symbol']: h for h in portfolio.get('holdings', [])}
        
        # Build suggestion
        suggestions = {}
        
        # Keep strong positions
        for symbol, holding in current_holdings.items():
            if holding.get('signal_strength', 0) > 0.6:
                suggestions[symbol] = holding.get('current_weight', 0)
        
        # Add new signals
        for signal in new_signals:
            symbol = signal.get('symbol', '')
            strength = signal.get('strength', 0)
            
            if strength > 0.5:
                # Allocate based on strength
                alloc = min(strength * 0.1, 0.05)  # 5% max per new signal
                suggestions[symbol] = alloc
        
        return suggestions
    
    def monitor_drift(
        self,
        portfolio: Dict,
    ) -> Dict:
        """Monitor portfolio drift in detail.
        
        Args:
            portfolio: Portfolio to monitor
            
        Returns:
            Detailed drift report
        """
        holdings = portfolio.get('holdings', [])
        drift_metrics = self.calculate_drift_metrics(portfolio)
        
        report = {
            'timestamp': datetime.utcnow().isoformat(),
            'total_drift': drift_metrics.get('total_drift', 0),
            'avg_drift': drift_metrics.get('avg_drift', 0),
            'needs_rebalancing': self.detect_drift(portfolio),
            'drift_details': {}
        }
        
        for holding in holdings:
            symbol = holding.get('symbol', '')
            drift = drift_metrics.get(symbol, 0)
            
            report['drift_details'][symbol] = {
                'current_weight': holding.get('current_weight', 0),
                'target_weight': holding.get('target_weight', 0),
                'drift': drift,
                'drift_pct': drift * 100,
            }
        
        return report
