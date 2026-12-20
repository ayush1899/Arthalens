"""Champion/Challenger Framework - A/B testing for model deployment.

Workflow:
1. Champion: Current production model
2. Challenger: Candidate model being tested
3. A/B Split: Route % of traffic to each
4. Monitor: Track performance on both
5. Decide: Promote challenger or rollback
6. Gradual Rollout: Increase challenger % over time

Features:
- Configurable traffic split
- Statistical significance testing
- Automatic promotion/rollback
- Gradual rollout schedule
- Per-user/per-request routing
- Shadow mode (predict both, use champion)

Point-in-Time Safe:
- All predictions timestamped
- No target leakage
- Realistic evaluation
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class ABTestStatus(str, Enum):
    """A/B test status."""
    
    PENDING = "pending"  # Waiting to start
    ACTIVE = "active"  # Running
    COMPLETED = "completed"  # Test finished
    PROMOTING = "promoting"  # Gradually promoting challenger
    PROMOTED = "promoted"  # Challenger is new champion
    ROLLED_BACK = "rolled_back"  # Reverted to champion


@dataclass
class ABTestConfig:
    """Configuration for A/B test."""
    
    test_id: str
    champion_version_id: int
    challenger_version_id: int
    
    # Traffic split
    initial_challenger_pct: float = 0.1  # 10% to challenger initially
    max_challenger_pct: float = 1.0  # 100% (fully promoted)
    
    # Rollout schedule
    rollout_duration_days: int = 7
    rollout_step_pct: float = 0.1  # Increase by 10% per step
    rollout_step_interval_hours: int = 24
    
    # Evaluation
    min_samples_for_decision: int = 1000
    min_test_duration_hours: int = 24
    
    # Decision thresholds
    min_improvement_pct: float = 2.0  # Must improve by at least 2%
    max_degradation_pct: float = 1.0  # Won't tolerate >1% degradation
    
    # Statistical significance (p-value)
    significance_level: float = 0.05  # 95% confidence
    
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


@dataclass
class ABTestResult:
    """Result of A/B test."""
    
    test_id: str
    champion_version_id: int
    challenger_version_id: int
    
    # Metrics
    champion_accuracy: float
    challenger_accuracy: float
    accuracy_improvement_pct: float
    
    champion_sharpe: float
    challenger_sharpe: float
    sharpe_improvement_pct: float
    
    # Sample sizes
    champion_samples: int
    challenger_samples: int
    total_samples: int
    
    # Statistical significance
    p_value: float
    is_significant: bool
    
    # Decision
    decision: str  # 'promote', 'keep_as_challenger', 'rollback', 'inconclusive'
    decision_reason: str
    
    # Timeline
    test_started_at: datetime
    test_ended_at: datetime
    test_duration_hours: float
    
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


class ABTestRunner:
    """Runs A/B tests between champion and challenger.
    
    Responsibilities:
    - Route requests to champion/challenger
    - Track predictions and outcomes
    - Calculate metrics
    - Statistical significance testing
    - Decision making (promote/rollback/continue)
    - Gradual rollout
    
    Example:
        >>> runner = ABTestRunner(registry, config)
        >>> runner.start_test()
        >>> prediction = runner.predict(features)  # Returns champion or challenger
        >>> runner.record_outcome(prediction_id, actual)
    """
    
    def __init__(
        self,
        config: ABTestConfig,
        registry: Any,
        db_session: Any = None,
    ):
        """Initialize A/B test runner.
        
        Args:
            config: ABTestConfig
            registry: Model registry
            db_session: Database session
        """
        self.config = config
        self.registry = registry
        self.db = db_session
        self.logger = logger
        
        self.status = ABTestStatus.PENDING
        self.started_at: Optional[datetime] = None
        self.current_challenger_pct = config.initial_challenger_pct
        
        self.champion_predictions: List[Dict[str, Any]] = []
        self.challenger_predictions: List[Dict[str, Any]] = []
    
    def start_test(self) -> None:
        """Start the A/B test.
        
        Initializes:
        - Start time
        - Initial traffic split
        - Logging
        """
        self.status = ABTestStatus.ACTIVE
        self.started_at = datetime.utcnow()
        
        self.logger.info(
            f"Starting A/B test {self.config.test_id}: "
            f"champion {self.config.champion_version_id} "
            f"vs challenger {self.config.challenger_version_id}"
        )
        
        self.logger.info(
            f"Initial traffic split: {100-self.current_challenger_pct*100:.0f}% "
            f"champion, {self.current_challenger_pct*100:.0f}% challenger"
        )
        
        # In DB: INSERT test record
    
    def predict(
        self,
        features: np.ndarray,
        prediction_id: str,
    ) -> Dict[str, Any]:
        """Generate prediction, routing to champion or challenger.
        
        Args:
            features: Input features
            prediction_id: Unique prediction ID
            
        Returns:
            Dict with:
            - prediction_id
            - model_used: 'champion' or 'challenger'
            - champion_probs: Probabilities from champion
            - challenger_probs: Probabilities from challenger (if shadow mode)
            - signal: Recommended signal
        """
        if self.status != ABTestStatus.ACTIVE:
            raise ValueError(f"Test not active: {self.status}")
        
        # Decide: champion or challenger
        use_challenger = np.random.random() < self.current_challenger_pct
        
        # Get models from registry
        champion = self.registry.get_version(self.config.champion_version_id)
        challenger = self.registry.get_version(self.config.challenger_version_id)
        
        # Always predict with champion (use champion if challenger fails)
        try:
            champion_probs = champion.predict(features)
        except Exception as e:
            self.logger.error(f"Champion prediction failed: {e}")
            champion_probs = np.ones(3) / 3
        
        # Optionally predict with challenger (shadow mode)
        challenger_probs = None
        try:
            challenger_probs = challenger.predict(features)
        except Exception as e:
            self.logger.warning(f"Challenger prediction failed: {e}")
        
        # Decide which to serve
        if use_challenger and challenger_probs is not None:
            served_probs = challenger_probs
            model_used = 'challenger'
        else:
            served_probs = champion_probs
            model_used = 'champion'
        
        result = {
            'prediction_id': prediction_id,
            'model_used': model_used,
            'champion_probs': champion_probs,
            'challenger_probs': challenger_probs,
            'served_probs': served_probs,
            'served_at': datetime.utcnow(),
        }
        
        # Record for analysis
        if model_used == 'champion':
            self.champion_predictions.append(result)
        else:
            self.challenger_predictions.append(result)
        
        return result
    
    def record_outcome(
        self,
        prediction_id: str,
        actual_outcome: int,  # 0=down, 1=neutral, 2=up
        actual_price: float,
    ) -> None:
        """Record actual market outcome for a prediction.
        
        Args:
            prediction_id: Prediction ID
            actual_outcome: Actual market direction
            actual_price: Actual market price
        """
        # In DB: UPDATE ab_test_predictions
        # SET actual_outcome, actual_price, evaluated_at
        # WHERE prediction_id = prediction_id
        
        # Find prediction in memory (for demo)
        for pred_list in [self.champion_predictions, self.challenger_predictions]:
            for pred in pred_list:
                if pred['prediction_id'] == prediction_id:
                    pred['actual_outcome'] = actual_outcome
                    pred['actual_price'] = actual_price
                    pred['evaluated_at'] = datetime.utcnow()
                    break
    
    def check_for_rollout_step(self) -> bool:
        """Check if it's time for next rollout step.
        
        Returns:
            True if rollout step taken, False otherwise
        """
        if not self.started_at:
            return False
        
        elapsed_hours = (datetime.utcnow() - self.started_at).total_seconds() / 3600
        expected_steps = elapsed_hours / self.config.rollout_step_interval_hours
        
        # Check if we should increase challenger percentage
        new_challenger_pct = min(
            self.config.initial_challenger_pct +
            (expected_steps * self.config.rollout_step_pct),
            self.config.max_challenger_pct,
        )
        
        if new_challenger_pct > self.current_challenger_pct:
            self.current_challenger_pct = new_challenger_pct
            self.logger.info(
                f"Rollout step: increased challenger to {new_challenger_pct*100:.0f}%"
            )
            return True
        
        return False
    
    def should_make_decision(self) -> bool:
        """Check if enough data collected to make decision.
        
        Returns:
            True if decision can be made
        """
        total_samples = len(self.champion_predictions) + len(self.challenger_predictions)
        
        if total_samples < self.config.min_samples_for_decision:
            return False
        
        if not self.started_at:
            return False
        
        elapsed_hours = (datetime.utcnow() - self.started_at).total_seconds() / 3600
        
        return elapsed_hours >= self.config.min_test_duration_hours
    
    def evaluate_and_decide(self) -> Optional[ABTestResult]:
        """Evaluate test results and make promotion/rollback decision.
        
        Returns:
            ABTestResult with decision, or None if too early to decide
        """
        if not self.should_make_decision():
            return None
        
        # Calculate metrics for each model
        champion_results = self._calculate_metrics(self.champion_predictions)
        challenger_results = self._calculate_metrics(self.challenger_predictions)
        
        # Compare
        accuracy_improvement = (
            (challenger_results['accuracy'] - champion_results['accuracy']) /
            max(0.001, champion_results['accuracy'])
        ) * 100
        
        sharpe_improvement = (
            (challenger_results['sharpe'] - champion_results['sharpe']) /
            max(0.001, abs(champion_results['sharpe']))
        ) * 100
        
        # Statistical significance test
        p_value = self._calculate_p_value(
            self.champion_predictions,
            self.challenger_predictions,
        )
        is_significant = p_value < self.config.significance_level
        
        # Decision logic
        decision = self._make_decision(
            accuracy_improvement,
            sharpe_improvement,
            is_significant,
            champion_results['accuracy'],
            challenger_results['accuracy'],
        )
        
        result = ABTestResult(
            test_id=self.config.test_id,
            champion_version_id=self.config.champion_version_id,
            challenger_version_id=self.config.challenger_version_id,
            champion_accuracy=champion_results['accuracy'],
            challenger_accuracy=challenger_results['accuracy'],
            accuracy_improvement_pct=accuracy_improvement,
            champion_sharpe=champion_results['sharpe'],
            challenger_sharpe=challenger_results['sharpe'],
            sharpe_improvement_pct=sharpe_improvement,
            champion_samples=len(self.champion_predictions),
            challenger_samples=len(self.challenger_predictions),
            total_samples=len(self.champion_predictions) + len(self.challenger_predictions),
            p_value=p_value,
            is_significant=is_significant,
            decision=decision,
            decision_reason=self._get_decision_reason(
                accuracy_improvement,
                sharpe_improvement,
                is_significant,
                decision,
            ),
            test_started_at=self.started_at,
            test_ended_at=datetime.utcnow(),
            test_duration_hours=(
                (datetime.utcnow() - self.started_at).total_seconds() / 3600
            ),
        )
        
        self.logger.info(
            f"A/B test decision: {decision} "
            f"(accuracy: {accuracy_improvement:+.1f}%, "
            f"sharpe: {sharpe_improvement:+.1f}%)"
        )
        
        # Execute decision
        if decision == 'promote':
            self.status = ABTestStatus.PROMOTED
            self.registry.promote_to_champion(
                self.config.challenger_version_id,
                promoted_by="ab_test_automation",
                reason=f"A/B test: {accuracy_improvement:+.1f}% accuracy improvement",
            )
        elif decision == 'rollback':
            self.status = ABTestStatus.ROLLED_BACK
            self.registry.demote_from_champion(
                self.config.challenger_version_id,
                demoted_by="ab_test_automation",
                reason=f"A/B test: Performance degradation",
            )
        
        return result
    
    def _calculate_metrics(
        self,
        predictions: List[Dict[str, Any]],
    ) -> Dict[str, float]:
        """Calculate accuracy and Sharpe ratio from predictions.
        
        Args:
            predictions: List of prediction dicts
            
        Returns:
            Dict with 'accuracy' and 'sharpe'
        """
        if not predictions:
            return {'accuracy': 0, 'sharpe': 0}
        
        # Filter predictions with outcomes
        evaluated = [p for p in predictions if 'actual_outcome' in p]
        
        if not evaluated:
            return {'accuracy': 0, 'sharpe': 0}
        
        # Accuracy
        correct = sum(
            1 for p in evaluated
            if np.argmax(p['served_probs']) == p['actual_outcome']
        )
        accuracy = correct / len(evaluated)
        
        # Sharpe ratio (simplified)
        returns = [p['actual_price'] / p.get('served_probs', [1, 1, 1])[2] for p in evaluated]
        returns = np.array(returns)
        
        if len(returns) > 1:
            sharpe = np.mean(returns) / (np.std(returns) + 1e-6) * np.sqrt(252)
        else:
            sharpe = 0
        
        return {'accuracy': accuracy, 'sharpe': sharpe}
    
    def _calculate_p_value(
        self,
        champion_predictions: List[Dict[str, Any]],
        challenger_predictions: List[Dict[str, Any]],
    ) -> float:
        """Calculate p-value using proportions test.
        
        Args:
            champion_predictions: Champion predictions
            challenger_predictions: Challenger predictions
            
        Returns:
            p-value (0-1)
        """
        # Simplified: use champion accuracy as baseline
        # In production: use proper statistical test
        
        champ_evaluated = [p for p in champion_predictions if 'actual_outcome' in p]
        chal_evaluated = [p for p in challenger_predictions if 'actual_outcome' in p]
        
        if not champ_evaluated or not chal_evaluated:
            return 1.0  # Insufficient data
        
        champ_correct = sum(
            1 for p in champ_evaluated
            if np.argmax(p['served_probs']) == p['actual_outcome']
        )
        chal_correct = sum(
            1 for p in chal_evaluated
            if np.argmax(p['served_probs']) == p['actual_outcome']
        )
        
        # Chi-square test approximation
        from scipy.stats import chi2_contingency
        
        contingency = np.array([
            [champ_correct, len(champ_evaluated) - champ_correct],
            [chal_correct, len(chal_evaluated) - chal_correct],
        ])
        
        try:
            chi2, p_value, dof, expected = chi2_contingency(contingency)
            return p_value
        except Exception:
            return 1.0
    
    def _make_decision(
        self,
        accuracy_improvement: float,
        sharpe_improvement: float,
        is_significant: bool,
        champion_accuracy: float,
        challenger_accuracy: float,
    ) -> str:
        """Make promotion/rollback decision.
        
        Args:
            accuracy_improvement: % improvement in accuracy
            sharpe_improvement: % improvement in Sharpe ratio
            is_significant: If p-value < threshold
            champion_accuracy: Champion accuracy
            challenger_accuracy: Challenger accuracy
            
        Returns:
            'promote', 'rollback', or 'keep_as_challenger'
        """
        # Rule 1: Significant improvement in accuracy
        if (accuracy_improvement >= self.config.min_improvement_pct and
            is_significant):
            return 'promote'
        
        # Rule 2: Performance degradation -> rollback
        if (accuracy_improvement < -self.config.max_degradation_pct and
            is_significant):
            return 'rollback'
        
        # Rule 3: Improvement in Sharpe but not accuracy
        if (sharpe_improvement >= self.config.min_improvement_pct and
            challenger_accuracy > champion_accuracy):
            return 'promote'
        
        # Default: continue testing
        return 'keep_as_challenger'
    
    def _get_decision_reason(
        self,
        accuracy_improvement: float,
        sharpe_improvement: float,
        is_significant: bool,
        decision: str,
    ) -> str:
        """Generate human-readable decision reason.
        
        Args:
            accuracy_improvement: % improvement
            sharpe_improvement: % improvement
            is_significant: Statistical significance
            decision: Decision made
            
        Returns:
            Reason string
        """
        if decision == 'promote':
            return (
                f"Statistically significant improvement: "
                f"accuracy +{accuracy_improvement:.1f}%, "
                f"sharpe +{sharpe_improvement:.1f}%"
            )
        elif decision == 'rollback':
            return f"Performance degradation: accuracy {accuracy_improvement:.1f}%"
        else:
            return (
                f"Continued testing: accuracy {accuracy_improvement:+.1f}%, "
                f"sharpe {sharpe_improvement:+.1f}%, "
                f"significance: {is_significant}"
            )
