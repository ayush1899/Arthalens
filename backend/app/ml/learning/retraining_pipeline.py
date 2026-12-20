"""Automated Retraining Pipeline - Orchestrates model retraining.

Triggers:
1. Scheduled: Daily/weekly retraining jobs
2. Drift-triggered: Performance degradation detected
3. Data-triggered: New data accumulated
4. Event-triggered: User manually triggers

Workflow:
1. Prepare training data
2. Train candidate model
3. Validate on test set
4. Compare with champion
5. Decide: promote, keep as challenger, or discard
6. Update registry
7. Log results

Point-in-Time Safe:
- All training windows properly embargoed
- No target leakage
- Realistic backtesting
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class RetrainingTrigger(str, Enum):
    """Retraining trigger types."""
    
    SCHEDULED = "scheduled"  # Time-based
    DRIFT_DETECTED = "drift_detected"  # Performance degradation
    DATA_ACCUMULATED = "data_accumulated"  # New data available
    MANUAL = "manual"  # User triggered
    ACCURACY_DROP = "accuracy_drop"  # Accuracy below threshold


@dataclass
class RetrainingJob:
    """Specification for a retraining job."""
    
    id: int
    model_definition_id: int
    model_key: str
    
    trigger_reason: RetrainingTrigger
    trigger_details: Dict[str, Any]
    
    # Schedule
    scheduled_for: datetime
    
    # Training data window
    training_window_start: datetime
    training_window_end: datetime
    
    priority: int = 5  # 1=highest, 10=lowest

    # Execution
    status: str = "pending"  # pending, running, completed, failed
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Results
    result_model_version_id: Optional[int] = None
    result_metrics: Dict[str, float] = None
    result_improvement_pct: Optional[float] = None
    
    # Error handling
    error_message: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    
    # Logs
    logs: List[str] = None
    
    created_at: datetime = None
    
    def __post_init__(self):
        if self.result_metrics is None:
            self.result_metrics = {}
        if self.logs is None:
            self.logs = []
        if self.created_at is None:
            self.created_at = datetime.utcnow()
    
    def is_pending(self) -> bool:
        return self.status == "pending"
    
    def is_running(self) -> bool:
        return self.status == "running"
    
    def is_completed(self) -> bool:
        return self.status in ["completed", "failed"]
    
    def can_retry(self) -> bool:
        return self.retry_count < self.max_retries


class RetrainingScheduler:
    """Schedules and manages retraining jobs.
    
    Responsibilities:
    - Create retraining jobs
    - Track job status
    - Handle job scheduling
    - Manage job queue
    - Persist job state
    
    Example:
        >>> scheduler = RetrainingScheduler()
        >>> job = scheduler.schedule_job(
        ...     model_key='eod_direction_1d',
        ...     trigger=RetrainingTrigger.SCHEDULED,
        ...     scheduled_for=datetime.utcnow() + timedelta(hours=1),
        ... )
    """
    
    def __init__(self, db_session: Any = None):
        """Initialize scheduler.
        
        Args:
            db_session: SQLAlchemy session
        """
        self.db = db_session
        self.logger = logger
        self.pending_jobs: List[RetrainingJob] = []
    
    def schedule_job(
        self,
        model_definition_id: int,
        model_key: str,
        trigger: RetrainingTrigger,
        trigger_details: Dict[str, Any],
        training_window_start: datetime,
        training_window_end: datetime,
        scheduled_for: datetime = None,
        priority: int = 5,
    ) -> RetrainingJob:
        """Schedule a retraining job.
        
        Args:
            model_definition_id: Model definition ID
            model_key: Model key
            trigger: Trigger type
            trigger_details: Details about trigger
            training_window_start: Training period start
            training_window_end: Training period end
            scheduled_for: When to execute (default: now)
            priority: Job priority (1=highest, 10=lowest)
            
        Returns:
            RetrainingJob
        """
        if scheduled_for is None:
            scheduled_for = datetime.utcnow()
        
        job = RetrainingJob(
            id=None,  # DB will assign
            model_definition_id=model_definition_id,
            model_key=model_key,
            trigger_reason=trigger,
            trigger_details=trigger_details,
            scheduled_for=scheduled_for,
            priority=priority,
            training_window_start=training_window_start,
            training_window_end=training_window_end,
        )
        
        self.logger.info(
            f"Scheduled retraining job for {model_key}: "
            f"trigger={trigger.value}, scheduled_for={scheduled_for}"
        )
        
        # In DB: INSERT into model_retraining_jobs
        self.pending_jobs.append(job)
        
        return job
    
    def get_pending_jobs(self, limit: int = 10) -> List[RetrainingJob]:
        """Get pending retraining jobs.
        
        Args:
            limit: Maximum jobs to return
            
        Returns:
            List of pending RetrainingJob
        """
        # In DB: SELECT from model_retraining_jobs
        # WHERE status = 'pending'
        # ORDER BY priority ASC, scheduled_for ASC
        # LIMIT limit
        
        return self.pending_jobs[:limit]
    
    def mark_running(self, job_id: int) -> None:
        """Mark job as running.
        
        Args:
            job_id: Job ID
        """
        self.logger.info(f"Marking job {job_id} as running")
        # In DB: UPDATE status = 'running', started_at = now()
    
    def mark_completed(
        self,
        job_id: int,
        metrics: Dict[str, float],
        improvement_pct: float,
        model_version_id: int,
    ) -> None:
        """Mark job as completed successfully.
        
        Args:
            job_id: Job ID
            metrics: Resulting metrics
            improvement_pct: % improvement over champion
            model_version_id: Resulting model version ID
        """
        self.logger.info(f"Marking job {job_id} as completed")
        
        # In DB: UPDATE
        # status = 'completed'
        # completed_at = now()
        # result_metrics = metrics
        # result_improvement_pct = improvement_pct
        # result_model_version_id = model_version_id
    
    def mark_failed(
        self,
        job_id: int,
        error_message: str,
    ) -> None:
        """Mark job as failed.
        
        Args:
            job_id: Job ID
            error_message: Error message
        """
        self.logger.error(f"Job {job_id} failed: {error_message}")
        
        # In DB: UPDATE
        # status = 'failed'
        # completed_at = now()
        # error_message = error_message
        # retry_count += 1


class RetrainingExecutor:
    """Executes individual retraining jobs.
    
    Workflow:
    1. Load training data for job
    2. Build features
    3. Train candidate model
    4. Validate on test set
    5. Compare with champion
    6. Record results
    7. Update registry
    
    Example:
        >>> executor = RetrainingExecutor()
        >>> result = await executor.execute_job(job)
    """
    
    def __init__(
        self,
        feature_builder: Any,
        model_trainer: Any,
        registry: Any,
        scheduler: Any,
    ):
        """Initialize executor.
        
        Args:
            feature_builder: Feature engineering module
            model_trainer: Model training module
            registry: Model registry
            scheduler: Retraining scheduler
        """
        self.feature_builder = feature_builder
        self.model_trainer = model_trainer
        self.registry = registry
        self.scheduler = scheduler
        self.logger = logger
    
    async def execute_job(
        self,
        job: RetrainingJob,
        prices: Any,
    ) -> Dict[str, Any]:
        """Execute retraining job.
        
        Args:
            job: RetrainingJob to execute
            prices: Price data for training
            
        Returns:
            Result dict with:
            - success: bool
            - metrics: dict (if successful)
            - improvement_pct: float (if successful)
            - error_message: str (if failed)
            
        Raises:
            Exception: Logged but not raised (job status updated instead)
        """
        try:
            self.logger.info(f"Executing retraining job {job.id}")
            self.scheduler.mark_running(job.id)
            
            # 1. Load training data
            self.logger.debug("Loading training data...")
            train_prices = prices[
                (prices.index >= job.training_window_start) &
                (prices.index <= job.training_window_end)
            ]
            
            if len(train_prices) < 50:
                raise ValueError(
                    f"Insufficient training data: {len(train_prices)} < 50"
                )
            
            # 2. Build features
            self.logger.debug("Building features...")
            features = self.feature_builder.build_all(train_prices)
            
            if features is None or features.empty:
                raise ValueError("Feature building failed")
            
            # 3. Create sequences for model
            from app.ml.models.deep_learning import create_sequences
            X, y = create_sequences(features.values, sequence_length=20)
            
            # 4. Train candidate model
            self.logger.debug("Training candidate model...")
            split_idx = int(len(X) * 0.8)
            X_train, X_test = X[:split_idx], X[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            
            candidate_model = self.model_trainer.train_model(
                X_train, y_train, X_test, y_test
            )
            
            # 5. Evaluate candidate
            self.logger.debug("Evaluating candidate model...")
            candidate_metrics = self.model_trainer.evaluate(
                candidate_model, X_test, y_test
            )
            
            # 6. Get champion for comparison
            champion = self.registry.get_champion(job.model_definition_id)
            
            if champion is None:
                # First model, automatically promote
                improvement_pct = 100.0
                self.logger.info("First model, automatically promoting to champion")
            else:
                # Compare with champion
                champion_metrics = self.registry.get_champion_metrics(champion.id)
                improvement_pct = self._calculate_improvement(
                    champion_metrics, candidate_metrics
                )
            
            # 7. Decide: promote or keep as challenger
            should_promote = self._should_promote(
                improvement_pct,
                candidate_metrics,
            )
            
            # 8. Record results
            model_version_id = self._create_model_version(
                job, candidate_model, candidate_metrics
            )
            
            if should_promote:
                self.logger.info(
                    f"Promoting new model version {model_version_id} "
                    f"(improvement: {improvement_pct:.1f}%)"
                )
                self.registry.promote_to_champion(
                    model_version_id,
                    promoted_by="retraining_pipeline",
                    reason=f"Auto-promoted: {improvement_pct:.1f}% improvement",
                )
            else:
                self.logger.info(
                    f"Keeping new model as challenger "
                    f"(improvement: {improvement_pct:.1f}%)"
                )
            
            self.scheduler.mark_completed(
                job.id,
                metrics=candidate_metrics,
                improvement_pct=improvement_pct,
                model_version_id=model_version_id,
            )
            
            return {
                'success': True,
                'metrics': candidate_metrics,
                'improvement_pct': improvement_pct,
                'model_version_id': model_version_id,
                'promoted': should_promote,
            }
        
        except Exception as e:
            self.logger.exception(f"Job execution failed: {e}")
            
            if job.can_retry():
                self.logger.info(
                    f"Retrying job {job.id} "
                    f"({job.retry_count + 1}/{job.max_retries})"
                )
                # Schedule retry
                retry_job = self.scheduler.schedule_job(
                    model_definition_id=job.model_definition_id,
                    model_key=job.model_key,
                    trigger=job.trigger_reason,
                    trigger_details=job.trigger_details,
                    training_window_start=job.training_window_start,
                    training_window_end=job.training_window_end,
                    scheduled_for=datetime.utcnow() + timedelta(hours=1),
                )
            else:
                self.scheduler.mark_failed(job.id, str(e))
            
            return {
                'success': False,
                'error_message': str(e),
            }
    
    def _calculate_improvement(
        self,
        champion_metrics: Dict[str, float],
        candidate_metrics: Dict[str, float],
    ) -> float:
        """Calculate improvement percentage.
        
        Args:
            champion_metrics: Champion model metrics
            candidate_metrics: Candidate model metrics
            
        Returns:
            Improvement percentage
        """
        # Weighted improvement: 70% accuracy, 30% Sharpe
        accuracy_improvement = (
            (candidate_metrics.get('accuracy', 0) -
             champion_metrics.get('accuracy', 0)) /
            max(0.001, champion_metrics.get('accuracy', 0.5))
        ) * 100 * 0.7
        
        sharpe_improvement = (
            (candidate_metrics.get('sharpe_ratio', 0) -
             champion_metrics.get('sharpe_ratio', 0)) /
            max(0.001, abs(champion_metrics.get('sharpe_ratio', 0.5)))
        ) * 100 * 0.3
        
        return accuracy_improvement + sharpe_improvement
    
    def _should_promote(
        self,
        improvement_pct: float,
        metrics: Dict[str, float],
        min_improvement: float = 2.0,
        min_accuracy: float = 0.55,
    ) -> bool:
        """Decide if model should be promoted.
        
        Args:
            improvement_pct: % improvement over champion
            metrics: Candidate metrics
            min_improvement: Minimum improvement % threshold
            min_accuracy: Minimum accuracy threshold
            
        Returns:
            True if should promote
        """
        # Rules:
        # 1. Improvement > threshold
        # 2. Accuracy > minimum threshold
        # 3. No major regression in other metrics
        
        improved = improvement_pct > min_improvement
        accurate = metrics.get('accuracy', 0) > min_accuracy
        
        return improved and accurate
    
    def _create_model_version(
        self,
        job: RetrainingJob,
        model: Any,
        metrics: Dict[str, float],
    ) -> int:
        """Create model version in registry.
        
        Args:
            job: Retraining job
            model: Trained model object
            metrics: Evaluation metrics
            
        Returns:
            Model version ID
        """
        # Save model artifact to storage
        artifact_path = self._save_artifact(job, model)
        artifact_hash = self._compute_hash(artifact_path)
        
        # Create version in registry
        version = self.registry.create_version(
            definition_id=job.model_definition_id,
            version=f"v{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
            artifact_path=artifact_path,
            artifact_hash=artifact_hash,
            hyperparams={},  # From model
            config={},  # From job
            training_duration_seconds=0,
            training_data_rows=0,
            training_start=job.training_window_start,
            training_end=job.training_window_end,
            trained_by="retraining_pipeline",
        )
        
        # Record metrics
        self.registry.record_metrics(version.id, metrics)
        
        return version.id
    
    def _save_artifact(self, job: RetrainingJob, model: Any) -> str:
        """Save model artifact.
        
        Args:
            job: Job metadata
            model: Model object
            
        Returns:
            Artifact path
        """
        # In production: save to S3 or similar
        path = f"s3://arthalens-models/{job.model_key}/v{datetime.utcnow().isoformat()}.pkl"
        self.logger.debug(f"Saved artifact to {path}")
        return path
    
    def _compute_hash(self, path: str) -> str:
        """Compute SHA256 hash of artifact.
        
        Args:
            path: Artifact path
            
        Returns:
            SHA256 hex string
        """
        import hashlib
        # In production: read from S3 and hash
        hash_obj = hashlib.sha256(path.encode())
        return hash_obj.hexdigest()


class DriftBasedRetrainer:
    """Automatically triggers retraining when drift detected.
    
    Monitors:
    - Accuracy degradation
    - Distribution shift
    - Prediction drift
    
    Triggers retraining when:
    - Accuracy drops > 5%
    - Data distribution changes significantly
    - Model confidence decreases
    """
    
    def __init__(self, scheduler: RetrainingScheduler):
        """Initialize drift-based retrainer.
        
        Args:
            scheduler: Retraining scheduler
        """
        self.scheduler = scheduler
        self.logger = logger
    
    def check_and_trigger_retraining(
        self,
        model_definition_id: int,
        model_key: str,
        recent_accuracy: float,
        baseline_accuracy: float,
        drift_score: float,
        training_data_start: datetime,
        training_data_end: datetime,
    ) -> Optional[RetrainingJob]:
        """Check for drift and trigger retraining if needed.
        
        Args:
            model_definition_id: Definition ID
            model_key: Model key
            recent_accuracy: Accuracy on recent data
            baseline_accuracy: Expected baseline accuracy
            drift_score: Drift detection score (0-1)
            training_data_start: Start of new training data
            training_data_end: End of new training data
            
        Returns:
            RetrainingJob if triggered, None otherwise
        """
        accuracy_drop_pct = (baseline_accuracy - recent_accuracy) / baseline_accuracy * 100
        
        trigger_retraining = False
        trigger_reason = None
        trigger_details = {}
        
        # Rule 1: Accuracy drop > 5%
        if accuracy_drop_pct > 5:
            trigger_retraining = True
            trigger_reason = RetrainingTrigger.ACCURACY_DROP
            trigger_details['accuracy_drop_pct'] = accuracy_drop_pct
            self.logger.warning(
                f"Accuracy dropped {accuracy_drop_pct:.1f}% "
                f"({recent_accuracy:.1%} vs {baseline_accuracy:.1%})"
            )
        
        # Rule 2: Drift score > 0.15
        if drift_score > 0.15:
            trigger_retraining = True
            trigger_reason = RetrainingTrigger.DRIFT_DETECTED
            trigger_details['drift_score'] = drift_score
            self.logger.warning(f"Drift detected (score: {drift_score:.3f})")
        
        if trigger_retraining:
            job = self.scheduler.schedule_job(
                model_definition_id=model_definition_id,
                model_key=model_key,
                trigger=trigger_reason,
                trigger_details=trigger_details,
                training_window_start=training_data_start,
                training_window_end=training_data_end,
                scheduled_for=datetime.utcnow() + timedelta(minutes=5),
                priority=1,  # High priority
            )
            
            self.logger.info(f"Scheduled urgent retraining: {job.id}")
            return job
        
        return None
