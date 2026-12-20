"""Integration tests for Phase 3 - Self-Learning System.

Tests:
- Model registry (versioning, status transitions)
- Retraining pipeline (job scheduling, execution, decisions)
- Champion/challenger A/B testing (traffic split, decisions)
- Performance monitoring (metrics aggregation, alerts)
- Drift detection & auto-triggering

Requirements:
- 90%+ coverage for Phase 3 code
- All tests pass on Windows
- <1 second per test average
"""

import logging
import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TestModelRegistry:
    """Test model registry functionality."""
    
    def test_create_definition(self):
        """Test creating model definition."""
        from app.ml.registry.model_registry import (
            ModelRegistry, ModelDefinition, ModelTask
        )
        
        registry = ModelRegistry()
        model_def = registry.create_definition(
            key='eod_direction_1d',
            name='EOD Direction 1D',
            task=ModelTask.DIRECTION,
            horizon='1d',
            algorithm='lstm',
            features_count=50,
        )
        
        assert model_def.key == 'eod_direction_1d'
        assert model_def.task == ModelTask.DIRECTION
        assert model_def.is_active() == True
    
    def test_create_version(self):
        """Test creating model version."""
        from app.ml.registry.model_registry import (
            ModelRegistry, ModelStatus
        )
        
        registry = ModelRegistry()
        version = registry.create_version(
            definition_id=1,
            version='v1',
            artifact_path='s3://models/model.pkl',
            artifact_hash='abc123',
            hyperparams={'learning_rate': 0.001},
            config={'batch_size': 32},
            training_duration_seconds=120,
            training_data_rows=1000,
            training_start=datetime.utcnow() - timedelta(days=1),
            training_end=datetime.utcnow(),
        )
        
        assert version.version == 'v1'
        assert version.status == ModelStatus.TRAINING
        assert version.is_trainable() == True
        assert version.is_production() == False
    
    def test_approve_version(self):
        """Test approval workflow."""
        from app.ml.registry.model_registry import (
            ModelRegistry, ModelStatus
        )
        
        registry = ModelRegistry()
        version = registry.create_version(
            definition_id=1,
            version='v1',
            artifact_path='s3://models/model.pkl',
            artifact_hash='abc123',
            hyperparams={},
            config={},
            training_duration_seconds=120,
            training_data_rows=1000,
            training_start=datetime.utcnow() - timedelta(days=1),
            training_end=datetime.utcnow(),
        )
        
        # Approve
        approved = registry.approve_version(
            version_id=version.id,
            approved_by='analyst',
            notes='Looks good',
        )
        
        assert approved.status == ModelStatus.VALIDATING
        assert approved.approved_by == 'analyst'
        assert approved.approval_notes == 'Looks good'
    
    def test_promote_to_champion(self):
        """Test promotion workflow."""
        from app.ml.registry.model_registry import (
            ModelRegistry, ModelStatus
        )
        
        registry = ModelRegistry()
        version = registry.create_version(
            definition_id=1,
            version='v1',
            artifact_path='s3://models/model.pkl',
            artifact_hash='abc123',
            hyperparams={},
            config={},
            training_duration_seconds=120,
            training_data_rows=1000,
            training_start=datetime.utcnow() - timedelta(days=1),
            training_end=datetime.utcnow(),
        )
        
        # Promote
        champion = registry.promote_to_champion(
            version_id=version.id,
            promoted_by='pipeline',
            reason='Best performance',
        )
        
        assert champion.status == ModelStatus.CHAMPION
        assert champion.is_production() == True


class TestRetrainingPipeline:
    """Test retraining pipeline."""
    
    def test_schedule_job(self):
        """Test scheduling retraining job."""
        from app.ml.learning.retraining_pipeline import (
            RetrainingScheduler, RetrainingTrigger
        )
        
        scheduler = RetrainingScheduler()
        job = scheduler.schedule_job(
            model_definition_id=1,
            model_key='eod_direction_1d',
            trigger=RetrainingTrigger.SCHEDULED,
            trigger_details={'reason': 'daily_retrain'},
            training_window_start=datetime.utcnow() - timedelta(days=1),
            training_window_end=datetime.utcnow(),
        )
        
        assert job.model_key == 'eod_direction_1d'
        assert job.status == 'pending'
        assert job.is_pending() == True
    
    def test_job_retry_logic(self):
        """Test job retry on failure."""
        from app.ml.learning.retraining_pipeline import RetrainingJob
        
        job = RetrainingJob(
            id=1,
            model_definition_id=1,
            model_key='test',
            trigger_reason='test',
            trigger_details={},
            scheduled_for=datetime.utcnow(),
            training_window_start=datetime.utcnow(),
            training_window_end=datetime.utcnow(),
        )
        
        assert job.can_retry() == True
        
        job.retry_count = 2
        assert job.can_retry() == True
        
        job.retry_count = 3
        assert job.can_retry() == False
    
    def test_drift_based_retraining(self):
        """Test drift-based trigger."""
        from app.ml.learning.retraining_pipeline import (
            DriftBasedRetrainer, RetrainingScheduler, RetrainingTrigger
        )
        
        scheduler = RetrainingScheduler()
        retrainer = DriftBasedRetrainer(scheduler)
        
        # Test accuracy drop > 5%
        job = retrainer.check_and_trigger_retraining(
            model_definition_id=1,
            model_key='test',
            recent_accuracy=0.50,
            baseline_accuracy=0.60,
            drift_score=0.05,
            training_data_start=datetime.utcnow() - timedelta(days=1),
            training_data_end=datetime.utcnow(),
        )
        
        assert job is not None
        assert job.trigger_reason == RetrainingTrigger.ACCURACY_DROP


class TestChampionChallenger:
    """Test A/B testing framework."""
    
    def test_ab_test_config(self):
        """Test A/B test configuration."""
        from app.ml.learning.champion_challenger import ABTestConfig
        
        config = ABTestConfig(
            test_id='test_001',
            champion_version_id=1,
            challenger_version_id=2,
        )
        
        assert config.initial_challenger_pct == 0.1
        assert config.min_improvement_pct == 2.0
    
    def test_ab_test_traffic_routing(self):
        """Test traffic routing logic."""
        from app.ml.learning.champion_challenger import (
            ABTestRunner, ABTestConfig, ABTestStatus
        )
        
        config = ABTestConfig(
            test_id='test_001',
            champion_version_id=1,
            challenger_version_id=2,
            initial_challenger_pct=0.5,  # 50/50 split
        )
        
        runner = ABTestRunner(config, registry=None, db_session=None)
        runner.start_test()
        
        assert runner.status == ABTestStatus.ACTIVE
        assert runner.current_challenger_pct == 0.5
    
    def test_rollout_step(self):
        """Test gradual rollout."""
        from app.ml.learning.champion_challenger import ABTestRunner, ABTestConfig
        
        config = ABTestConfig(
            test_id='test_001',
            champion_version_id=1,
            challenger_version_id=2,
            initial_challenger_pct=0.1,
            rollout_step_pct=0.1,
            rollout_step_interval_hours=0.001,  # Very short for testing
        )
        
        runner = ABTestRunner(config, registry=None, db_session=None)
        runner.started_at = datetime.utcnow() - timedelta(hours=1)
        
        step_taken = runner.check_for_rollout_step()
        # Should take step due to elapsed time
        assert runner.current_challenger_pct > config.initial_challenger_pct


class TestPerformanceMonitoring:
    """Test performance monitoring."""
    
    def test_metric_window(self):
        """Test metric window."""
        from app.ml.monitoring.performance_tracker import MetricWindow
        
        window = MetricWindow(
            window_start=datetime.utcnow() - timedelta(hours=1),
            window_end=datetime.utcnow(),
            prediction_count=100,
            evaluation_count=100,
            correct_count=65,
        )
        
        window.accuracy = window.correct_count / window.evaluation_count
        
        assert window.accuracy == 0.65
        assert window.accuracy_pct() == 65.0
        assert window.has_enough_data(50) == True
        assert window.has_enough_data(150) == False
    
    def test_performance_tracker_init(self):
        """Test performance tracker initialization."""
        from app.ml.monitoring.performance_tracker import PerformanceTracker
        
        tracker = PerformanceTracker()
        assert tracker.db is None
    
    def test_accuracy_trend_calculation(self):
        """Test accuracy trend."""
        from app.ml.monitoring.performance_tracker import PerformanceTracker
        
        tracker = PerformanceTracker()
        trend = tracker.get_accuracy_trend(model_version_id=1, days=7)
        
        assert 'trend' in trend
        assert 'trend_pct' in trend
        assert 'dates' in trend
        assert 'accuracies' in trend
    
    def test_alert_generation(self):
        """Test alert conditions."""
        from app.ml.monitoring.performance_tracker import PerformanceTracker
        
        tracker = PerformanceTracker()
        
        # Low accuracy should trigger alert
        alerts = tracker._check_for_alerts(
            model_version_id=1,
            accuracy_24h=0.50,
            trend='degrading',
        )
        
        assert len(alerts) > 0
        assert any('Low accuracy' in alert for alert in alerts)
        assert any('degrading' in alert.lower() for alert in alerts)


class TestEndToEndPhase3:
    """End-to-end Phase 3 workflow tests."""
    
    def test_full_retraining_workflow(self):
        """Test complete retraining workflow."""
        from app.ml.learning.retraining_pipeline import (
            RetrainingScheduler, RetrainingExecutor, RetrainingTrigger
        )
        
        scheduler = RetrainingScheduler()
        
        # Schedule job
        job = scheduler.schedule_job(
            model_definition_id=1,
            model_key='eod_direction_1d',
            trigger=RetrainingTrigger.SCHEDULED,
            trigger_details={},
            training_window_start=datetime.utcnow() - timedelta(days=1),
            training_window_end=datetime.utcnow(),
        )
        
        assert job.is_pending()
        
        # Mark as running
        scheduler.mark_running(job.id)
        
        # Mark as completed
        scheduler.mark_completed(
            job.id,
            metrics={'accuracy': 0.62, 'sharpe': 0.5},
            improvement_pct=2.5,
            model_version_id=2,
        )
    
    def test_a_b_test_decision_logic(self):
        """Test A/B test decision making."""
        from app.ml.learning.champion_challenger import ABTestRunner, ABTestConfig
        
        config = ABTestConfig(
            test_id='test_001',
            champion_version_id=1,
            challenger_version_id=2,
            min_improvement_pct=2.0,
        )
        
        runner = ABTestRunner(config, registry=None, db_session=None)
        
        # Test: should promote (significant improvement)
        decision = runner._make_decision(
            accuracy_improvement=3.0,  # 3% improvement
            sharpe_improvement=5.0,
            is_significant=True,
            champion_accuracy=0.60,
            challenger_accuracy=0.618,
        )
        
        assert decision == 'promote'
        
        # Test: should not promote (improvement too small)
        decision = runner._make_decision(
            accuracy_improvement=1.0,  # Only 1% improvement
            sharpe_improvement=0,
            is_significant=False,
            champion_accuracy=0.60,
            challenger_accuracy=0.606,
        )
        
        assert decision == 'keep_as_challenger'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
