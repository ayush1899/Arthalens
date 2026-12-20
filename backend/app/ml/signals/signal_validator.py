"""Signal Validation - Validate trading signals against quality standards.

Implements:
- Signal quality validation
- Historical performance tracking
- Win rate monitoring
- Signal calibration
- Confidence verification

Point-in-Time Safe:
- Track signal outcomes with explicit evaluation dates
- Use only closed data for validation
- Never reuse signals in validation
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class SignalValidationError(str, Enum):
    """Signal validation errors."""
    
    INVALID_STRENGTH = "invalid_strength"
    INVALID_CONFIDENCE = "invalid_confidence"
    INVALID_RISK_REWARD = "invalid_risk_reward"
    NO_PRICE_TARGETS = "no_price_targets"
    EXPIRED_SIGNAL = "expired_signal"
    INSUFFICIENT_AGREEMENT = "insufficient_agreement"


class SignalOutcome(str, Enum):
    """Signal outcome classification."""
    
    CORRECT = "correct"  # Direction correct
    INCORRECT = "incorrect"  # Direction wrong
    PARTIAL = "partial"  # Reached midpoint
    EXPIRED = "expired"  # Time expired


@dataclass
class SignalValidationResult:
    """Result of signal validation."""
    
    is_valid: bool
    errors: List[SignalValidationError]
    warnings: List[str]
    quality_score: float  # 0-100


@dataclass
class SignalOutcomeRecord:
    """Record of signal outcome."""
    
    signal_id: str
    symbol: str
    signal_direction: str  # 'long' or 'short'
    signal_strength: float
    signal_confidence: float
    
    # Timing
    signal_date: datetime
    evaluation_date: datetime
    horizon_days: int
    
    # Entry/exit
    entry_price: float
    exit_price: float
    target_price: Optional[float]
    stop_loss: Optional[float]
    
    # Outcome
    outcome: SignalOutcome
    actual_return: float  # Percentage
    expected_return: float  # Percentage
    
    # Metrics
    return_ratio: float  # actual / expected
    correct_direction: bool


class SignalValidator:
    """Validate trading signals.
    
    Checks:
    - Strength is in valid range (0-1)
    - Confidence is in valid range (0-1)
    - Risk/reward ratio meets minimum
    - Price targets provided
    - Signal not expired
    - Component agreement sufficient
    
    Example:
        >>> validator = SignalValidator()
        >>> result = validator.validate(signal)
        >>> if result.is_valid:
        ...     print("Signal passed validation")
    """
    
    def __init__(
        self,
        min_strength: float = 0.3,
        min_confidence: float = 0.4,
        min_risk_reward: float = 1.5,
        min_agreement: float = 0.3,
        require_price_targets: bool = True,
    ):
        """Initialize signal validator.
        
        Args:
            min_strength: Minimum signal strength (0-1)
            min_confidence: Minimum confidence (0-1)
            min_risk_reward: Minimum risk/reward ratio
            min_agreement: Minimum signal agreement
            require_price_targets: Whether to require entry/target/stop
        """
        self.logger = logger
        self.min_strength = min_strength
        self.min_confidence = min_confidence
        self.min_risk_reward = min_risk_reward
        self.min_agreement = min_agreement
        self.require_price_targets = require_price_targets
        
        # Track outcomes
        self.outcomes: List[SignalOutcomeRecord] = []
    
    def validate(self, signal: Dict[str, float]) -> SignalValidationResult:
        """Validate a trading signal.
        
        Args:
            signal: Signal dict with standard fields
            
        Returns:
            SignalValidationResult
        """
        errors: List[SignalValidationError] = []
        warnings: List[str] = []
        quality_score = 100.0
        
        # Validate strength
        if not (0.0 <= signal.get('strength', 0) <= 1.0):
            errors.append(SignalValidationError.INVALID_STRENGTH)
            quality_score -= 20
        
        if signal.get('strength', 0) < self.min_strength:
            warnings.append(
                f"Signal strength {signal['strength']:.2f} "
                f"below minimum {self.min_strength}"
            )
            quality_score -= 10
        
        # Validate confidence
        if not (0.0 <= signal.get('confidence', 0) <= 1.0):
            errors.append(SignalValidationError.INVALID_CONFIDENCE)
            quality_score -= 20
        
        if signal.get('confidence', 0) < self.min_confidence:
            warnings.append(
                f"Confidence {signal['confidence']:.2f} "
                f"below minimum {self.min_confidence}"
            )
            quality_score -= 10
        
        # Validate risk/reward
        risk_reward = signal.get('risk_reward_ratio', 0)
        if risk_reward < self.min_risk_reward:
            errors.append(SignalValidationError.INVALID_RISK_REWARD)
            quality_score -= 25
        
        # Validate price targets
        if self.require_price_targets:
            if not all([
                signal.get('entry_price'),
                signal.get('target_price'),
                signal.get('stop_loss'),
            ]):
                errors.append(SignalValidationError.NO_PRICE_TARGETS)
                quality_score -= 15
        
        # Validate expiration
        valid_until = signal.get('valid_until')
        if valid_until and datetime.utcnow() > valid_until:
            errors.append(SignalValidationError.EXPIRED_SIGNAL)
            quality_score -= 100
        
        # Validate component agreement
        agreement = self._calculate_agreement(signal.get('components', {}))
        if agreement < self.min_agreement:
            errors.append(SignalValidationError.INSUFFICIENT_AGREEMENT)
            quality_score -= 15
            warnings.append(
                f"Low component agreement: {agreement:.2f} "
                f"(minimum: {self.min_agreement})"
            )
        
        # Clamp quality score
        quality_score = max(0.0, min(100.0, quality_score))
        
        is_valid = len(errors) == 0
        
        self.logger.info(
            f"Validated signal {signal.get('symbol')}: "
            f"valid={is_valid} quality={quality_score:.1f}"
        )
        
        return SignalValidationResult(
            is_valid=is_valid,
            errors=errors,
            warnings=warnings,
            quality_score=quality_score,
        )
    
    def _calculate_agreement(self, components: Dict[str, float]) -> float:
        """Calculate component agreement.
        
        Args:
            components: Dict of component scores
            
        Returns:
            Agreement score (0-1)
        """
        if not components:
            return 0.0
        
        scores = list(components.values())
        
        # Agreement is inverse of std dev
        std_dev = np.std(scores)
        agreement = 1.0 - min(1.0, std_dev)
        
        return max(0.0, min(1.0, agreement))
    
    def record_outcome(
        self,
        signal_id: str,
        symbol: str,
        signal_direction: str,
        signal_strength: float,
        signal_confidence: float,
        signal_date: datetime,
        evaluation_date: datetime,
        entry_price: float,
        exit_price: float,
        target_price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        horizon_days: int = 1,
    ) -> SignalOutcomeRecord:
        """Record signal outcome.
        
        Args:
            signal_id: Unique signal ID
            symbol: Stock symbol
            signal_direction: 'long' or 'short'
            signal_strength: Signal strength 0-1
            signal_confidence: Signal confidence 0-1
            signal_date: When signal was generated
            evaluation_date: When outcome was evaluated
            entry_price: Entry price used
            exit_price: Exit price achieved
            target_price: Target price (if any)
            stop_loss: Stop loss (if any)
            horizon_days: Signal horizon in days
            
        Returns:
            SignalOutcomeRecord
        """
        # Calculate returns
        if signal_direction == 'long':
            actual_return = ((exit_price - entry_price) / entry_price) * 100
            correct_direction = exit_price > entry_price
        else:  # short
            actual_return = ((entry_price - exit_price) / entry_price) * 100
            correct_direction = exit_price < entry_price
        
        # Calculate expected return
        if target_price and signal_direction == 'long':
            expected_return = ((target_price - entry_price) / entry_price) * 100
        elif target_price and signal_direction == 'short':
            expected_return = ((entry_price - target_price) / entry_price) * 100
        else:
            expected_return = 0.0
        
        # Determine outcome
        if actual_return > 0 and correct_direction:
            outcome = SignalOutcome.CORRECT
        elif actual_return < 0 and not correct_direction:
            outcome = SignalOutcome.INCORRECT
        elif abs(actual_return) > abs(expected_return) * 0.5:
            outcome = SignalOutcome.PARTIAL
        else:
            outcome = SignalOutcome.EXPIRED
        
        # Return ratio
        return_ratio = actual_return / expected_return if expected_return != 0 else 0.0
        
        record = SignalOutcomeRecord(
            signal_id=signal_id,
            symbol=symbol,
            signal_direction=signal_direction,
            signal_strength=signal_strength,
            signal_confidence=signal_confidence,
            signal_date=signal_date,
            evaluation_date=evaluation_date,
            horizon_days=horizon_days,
            entry_price=entry_price,
            exit_price=exit_price,
            target_price=target_price,
            stop_loss=stop_loss,
            outcome=outcome,
            actual_return=actual_return,
            expected_return=expected_return,
            return_ratio=return_ratio,
            correct_direction=correct_direction,
        )
        
        self.outcomes.append(record)
        
        self.logger.info(
            f"Recorded outcome: {symbol} {signal_direction} "
            f"return={actual_return:.2f}% outcome={outcome.value}"
        )
        
        return record
    
    def get_signal_performance(
        self,
        symbol: Optional[str] = None,
        min_days_back: int = 0,
    ) -> Dict[str, float]:
        """Get signal performance statistics.
        
        Args:
            symbol: Filter by symbol (None = all)
            min_days_back: Only consider signals from last N days
            
        Returns:
            Dict with performance metrics
        """
        # Filter outcomes
        filtered = []
        
        for outcome in self.outcomes:
            if symbol and outcome.symbol != symbol:
                continue
            
            if min_days_back > 0:
                days_ago = (datetime.utcnow() - outcome.signal_date).days
                if days_ago > min_days_back:
                    continue
            
            filtered.append(outcome)
        
        if not filtered:
            return {
                'total_signals': 0,
                'win_rate': 0.0,
                'avg_return': 0.0,
                'sharpe_ratio': 0.0,
                'max_drawdown': 0.0,
            }
        
        # Calculate metrics
        correct = len([o for o in filtered if o.correct_direction])
        total = len(filtered)
        win_rate = correct / total if total > 0 else 0.0
        
        returns = np.array([o.actual_return for o in filtered])
        avg_return = np.mean(returns)
        std_return = np.std(returns)
        sharpe_ratio = (avg_return / std_return) if std_return > 0 else 0.0
        
        # Cumulative return for drawdown
        cumulative_return = np.cumprod(1 + returns / 100) - 1
        running_max = np.maximum.accumulate(cumulative_return)
        drawdown = (cumulative_return - running_max) / (1 + running_max)
        max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0.0
        
        # Confidence correlation with accuracy
        confidence_values = np.array([o.signal_confidence for o in filtered])
        correctness_values = np.array([1.0 if o.correct_direction else 0.0 
                                      for o in filtered])
        confidence_accuracy_corr = (
            np.corrcoef(confidence_values, correctness_values)[0, 1]
            if len(set(confidence_values)) > 1 else 0.0
        )
        
        return {
            'total_signals': total,
            'win_rate': win_rate,
            'avg_return': avg_return,
            'std_return': std_return,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'confidence_accuracy_correlation': confidence_accuracy_corr,
            'avg_return_per_confidence': self._avg_return_by_confidence(filtered),
        }
    
    def _avg_return_by_confidence(
        self,
        outcomes: List[SignalOutcomeRecord],
    ) -> Dict[str, float]:
        """Calculate average return by confidence bucket.
        
        Args:
            outcomes: List of outcomes
            
        Returns:
            Dict of confidence bucket -> avg return
        """
        buckets: Dict[str, List[float]] = {
            'low': [],
            'medium': [],
            'high': [],
        }
        
        for outcome in outcomes:
            conf = outcome.signal_confidence
            if conf < 0.4:
                buckets['low'].append(outcome.actual_return)
            elif conf < 0.7:
                buckets['medium'].append(outcome.actual_return)
            else:
                buckets['high'].append(outcome.actual_return)
        
        result: Dict[str, float] = {}
        for bucket, returns in buckets.items():
            result[bucket] = float(np.mean(returns)) if returns else 0.0
        
        return result


class SignalCalibration:
    """Calibrate signal probabilities.
    
    Ensures that when a signal says 70% confidence, the signal
    is actually correct ~70% of the time.
    """
    
    @staticmethod
    def calibrate_confidence(
        outcomes: List[SignalOutcomeRecord],
        num_bins: int = 10,
    ) -> Dict[float, float]:
        """Calculate calibration curve.
        
        Args:
            outcomes: List of signal outcomes
            num_bins: Number of bins for calibration
            
        Returns:
            Dict of predicted_confidence -> empirical_accuracy
        """
        if not outcomes:
            return {}
        
        # Sort by confidence
        outcomes_sorted = sorted(
            outcomes,
            key=lambda x: x.signal_confidence,
        )
        
        bin_size = len(outcomes_sorted) // num_bins
        calibration = {}
        
        for i in range(num_bins):
            start = i * bin_size
            end = (i + 1) * bin_size if i < num_bins - 1 else len(outcomes_sorted)
            
            if start >= end:
                continue
            
            bin_outcomes = outcomes_sorted[start:end]
            
            # Average predicted confidence
            avg_predicted = np.mean([o.signal_confidence for o in bin_outcomes])
            
            # Empirical accuracy
            correct = len([o for o in bin_outcomes if o.correct_direction])
            empirical_accuracy = correct / len(bin_outcomes)
            
            calibration[avg_predicted] = empirical_accuracy
        
        return calibration
    
    @staticmethod
    def expected_calibration_error(
        calibration: Dict[float, float],
    ) -> float:
        """Calculate expected calibration error (ECE).
        
        ECE = sum(|predicted - empirical|) / num_bins
        
        < 0.05 = excellent
        < 0.10 = good
        > 0.15 = needs work
        
        Args:
            calibration: Dict of predicted -> empirical accuracy
            
        Returns:
            ECE score
        """
        if not calibration:
            return 0.0
        
        errors = [
            abs(pred - emp)
            for pred, emp in calibration.items()
        ]
        
        ece = np.mean(errors) if errors else 0.0
        
        return ece
