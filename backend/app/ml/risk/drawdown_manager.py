"""Drawdown Manager - Monitor and enforce drawdown limits.

Implements:
- Maximum drawdown tracking
- Drawdown limits enforcement
- Recovery time analysis
- Underwater period tracking
- Drawdown alerts

Point-in-Time Safe:
- Track drawdown at each timestamp
- Use closed prices only
- Historical lookback
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class DrawdownAlert(str, Enum):
    """Drawdown alert types."""
    
    WARNING = "warning"  # Approaching limit
    CRITICAL = "critical"  # Exceeded limit
    RECOVERY = "recovery"  # Recovered from drawdown


@dataclass
class DrawdownEvent:
    """Single drawdown event."""
    
    start_date: datetime
    end_date: Optional[datetime]
    start_value: float
    bottom_value: float
    end_value: Optional[float]
    
    # Metrics
    max_drawdown_pct: float
    duration_days: int
    recovery_days: Optional[int]
    
    # Status
    recovered: bool


class DrawdownManager:
    """Manage portfolio drawdown limits and tracking.
    
    Features:
    - Track maximum drawdown
    - Enforce drawdown limits
    - Alert on thresholds
    - Recovery tracking
    - Historical analysis
    
    Example:
        >>> manager = DrawdownManager(limit=-0.10)  # 10% limit
        >>> manager.update_value(datetime.utcnow(), current_value)
        >>> alert = manager.check_drawdown_limit()
    """
    
    def __init__(
        self,
        limit: float = -0.15,  # 15% max drawdown
        warning_threshold: float = -0.10,  # 10% warning
        lookback_days: int = 252,  # 1 year
    ):
        """Initialize drawdown manager.
        
        Args:
            limit: Maximum drawdown limit (negative value)
            warning_threshold: Warning threshold (negative value)
            lookback_days: Lookback period for analysis
        """
        self.logger = logger
        self.limit = limit
        self.warning_threshold = warning_threshold
        self.lookback_days = lookback_days
        
        # Tracking
        self.peak_value: float = 0.0
        self.peak_date: Optional[datetime] = None
        self.current_value: float = 0.0
        self.current_drawdown: float = 0.0
        
        # History
        self.value_history: Dict[datetime, float] = {}
        self.drawdown_events: List[DrawdownEvent] = []
    
    def update_value(
        self,
        timestamp: datetime,
        value: float,
    ) -> None:
        """Update portfolio value.
        
        Args:
            timestamp: Timestamp
            value: Portfolio value
        """
        self.value_history[timestamp] = value
        self.current_value = value
        
        # Update peak
        if value > self.peak_value:
            self.peak_value = value
            self.peak_date = timestamp
        
        # Calculate drawdown
        if self.peak_value > 0:
            self.current_drawdown = (value - self.peak_value) / self.peak_value
    
    def get_drawdown_pct(self) -> float:
        """Get current drawdown as percentage.
        
        Returns:
            Drawdown % (negative value)
        """
        return self.current_drawdown * 100
    
    def check_drawdown_limit(self) -> Optional[DrawdownAlert]:
        """Check if drawdown exceeds limits.
        
        Returns:
            Alert type or None
        """
        if self.current_drawdown <= self.limit:
            return DrawdownAlert.CRITICAL
        elif self.current_drawdown <= self.warning_threshold:
            return DrawdownAlert.WARNING
        
        return None
    
    def calculate_recovery_time(self) -> Optional[int]:
        """Calculate estimated recovery time.
        
        Returns:
            Days to recover to peak (or None)
        """
        if self.peak_value <= 0 or self.current_drawdown >= 0:
            return None
        
        # Daily recovery rate (assume average positive returns)
        values = list(self.value_history.values())
        if len(values) < 2:
            return None
        
        returns = np.diff(values) / values[:-1]
        avg_daily_return = np.mean(returns[returns > 0])
        
        if avg_daily_return <= 0:
            return None
        
        # Days needed to recover
        recovery_rate = 1 + avg_daily_return
        days_to_recover = np.log(self.peak_value / self.current_value) / np.log(recovery_rate)
        
        return max(0, int(np.ceil(days_to_recover)))
    
    def get_underwater_metrics(self) -> Dict[str, float]:
        """Get underwater period metrics.
        
        Returns:
            Dict with underwater statistics
        """
        if not self.value_history:
            return {}
        
        sorted_dates = sorted(self.value_history.keys())
        values = [self.value_history[d] for d in sorted_dates]
        
        # Cumulative values
        cumulative_values = np.array(values)
        running_max = np.maximum.accumulate(cumulative_values)
        drawdowns = (cumulative_values - running_max) / running_max
        
        # Underwater periods (drawdown > 0)
        underwater_days = np.sum(drawdowns < 0)
        total_days = len(drawdowns)
        
        # Average drawdown
        avg_underwater_dd = np.mean(drawdowns[drawdowns < 0]) if any(drawdowns < 0) else 0
        
        # Maximum underwater streak
        in_underwater = False
        max_underwater_streak = 0
        current_streak = 0
        
        for dd in drawdowns:
            if dd < 0:
                current_streak += 1
                max_underwater_streak = max(max_underwater_streak, current_streak)
            else:
                current_streak = 0
        
        return {
            'underwater_days': underwater_days,
            'total_days': total_days,
            'underwater_pct': (underwater_days / total_days * 100) if total_days > 0 else 0,
            'avg_underwater_drawdown': avg_underwater_dd * 100,
            'max_underwater_streak_days': max_underwater_streak,
        }
    
    def record_drawdown_event(
        self,
        start_date: datetime,
        end_date: Optional[datetime] = None,
        start_value: Optional[float] = None,
        bottom_value: Optional[float] = None,
        end_value: Optional[float] = None,
    ) -> DrawdownEvent:
        """Record a drawdown event.
        
        Args:
            start_date: When drawdown started
            end_date: When drawdown ended (None if ongoing)
            start_value: Portfolio value at start
            bottom_value: Lowest value
            end_value: Portfolio value at end
            
        Returns:
            DrawdownEvent
        """
        start_val = start_value or self.peak_value
        bottom_val = bottom_value or self.current_value
        end_val = end_value or self.current_value
        
        # Calculate metrics
        max_dd = (bottom_val - start_val) / start_val if start_val > 0 else 0
        duration = (end_date - start_date).days if end_date else 0
        
        # Recovery time
        recovery_days = None
        if end_date and end_val >= start_val:
            recovery_days = (end_date - start_date).days
        
        event = DrawdownEvent(
            start_date=start_date,
            end_date=end_date,
            start_value=start_val,
            bottom_value=bottom_val,
            end_value=end_val,
            max_drawdown_pct=max_dd * 100,
            duration_days=duration,
            recovery_days=recovery_days,
            recovered=end_val >= start_val,
        )
        
        self.drawdown_events.append(event)
        
        return event
    
    def get_drawdown_history(
        self,
        min_drawdown: float = -0.05,  # 5%
    ) -> List[DrawdownEvent]:
        """Get historical drawdown events above threshold.
        
        Args:
            min_drawdown: Minimum drawdown threshold
            
        Returns:
            List of drawdown events
        """
        return [
            e for e in self.drawdown_events
            if e.max_drawdown_pct <= min_drawdown * 100
        ]
    
    def calculate_calmar_ratio(
        self,
        annual_return: float,
    ) -> float:
        """Calculate Calmar ratio.
        
        Calmar = annual_return / max_drawdown
        (Higher is better)
        
        Args:
            annual_return: Annual return %
            
        Returns:
            Calmar ratio
        """
        max_dd = min(self.get_drawdown_pct(), -0.0001)  # Avoid division by zero
        
        if max_dd >= 0:
            return 0.0
        
        calmar = (annual_return / 100) / abs(max_dd / 100)
        
        return calmar
    
    def should_reduce_risk(self) -> bool:
        """Determine if portfolio should reduce risk exposure.
        
        Based on drawdown proximity to limit.
        
        Returns:
            True if should reduce risk
        """
        # Reduce if within 50% of limit
        limit_range = abs(self.limit - self.warning_threshold)
        reduction_threshold = self.limit + (limit_range * 0.5)
        
        return self.current_drawdown <= reduction_threshold
    
    def suggest_cash_level(self) -> float:
        """Suggest cash allocation to maintain drawdown limit.
        
        Returns:
            Suggested cash % (0-1)
        """
        if self.current_drawdown >= 0:
            return 0.0  # No reduction needed
        
        # Distance to limit
        distance_to_limit = self.limit - self.current_drawdown
        
        if distance_to_limit >= 0:
            return 0.0  # Safe
        
        # Suggest cash to build buffer
        suggested_cash = abs(distance_to_limit) * 1.5
        
        return min(1.0, suggested_cash)
