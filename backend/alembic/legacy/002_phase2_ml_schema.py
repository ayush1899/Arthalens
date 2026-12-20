"""Archived alternative schema (missing revision 001, superseded by 3a54b851a17b).

Revision ID: 002
Revises: 001
Create Date: 2024-12-21
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# Revision identifiers
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade():
    """Create tables for Phase 2 ML infrastructure."""
    
    # Model definitions table
    op.create_table(
        'model_definitions',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('key', sa.String(100), nullable=False, unique=True, index=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text),
        
        # Model metadata
        sa.Column('task', sa.String(50), nullable=False),  # 'direction', 'regression', 'volatility'
        sa.Column('horizon', sa.String(20), nullable=False),  # '1d', '5d', '1m'
        sa.Column('algorithm', sa.String(50), nullable=False),  # 'lstm', 'xgboost', 'ensemble', etc.
        
        sa.Column('features_count', sa.Integer),
        sa.Column('target_classes', sa.Integer),  # For classification
        
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('retired_at', sa.DateTime, nullable=True),
        
        sa.Index('idx_model_def_task_horizon', 'task', 'horizon'),
        sa.Index('idx_model_def_created', 'created_at'),
    )
    
    # Model versions table (artifact storage)
    op.create_table(
        'model_versions',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('definition_id', sa.Integer, sa.ForeignKey('model_definitions.id'), nullable=False),
        
        # Version metadata
        sa.Column('version', sa.String(50), nullable=False),  # 'v1', 'v2', 'candidate_2024_12_21'
        sa.Column('status', sa.String(50), nullable=False),  # 'training', 'validating', 'champion', 'challenger', 'retired'
        
        # Artifact storage
        sa.Column('artifact_path', sa.String(500), nullable=True),  # S3 or local path
        sa.Column('artifact_size_bytes', sa.BigInteger),
        sa.Column('artifact_hash', sa.String(64)),  # SHA256 for integrity
        
        # Hyperparameters
        sa.Column('hyperparams', postgresql.JSONB, nullable=True),
        sa.Column('config', postgresql.JSONB, nullable=True),
        
        # Training metadata
        sa.Column('trained_at', sa.DateTime),
        sa.Column('trained_by', sa.String(100)),  # User or pipeline name
        sa.Column('training_duration_seconds', sa.Float),
        sa.Column('training_data_rows', sa.Integer),
        
        # Approval
        sa.Column('approved_at', sa.DateTime, nullable=True),
        sa.Column('approved_by', sa.String(100), nullable=True),
        sa.Column('approval_notes', sa.Text),
        
        # Activation
        sa.Column('promoted_at', sa.DateTime, nullable=True),
        sa.Column('promoted_by', sa.String(100), nullable=True),
        sa.Column('promotion_reason', sa.String(500)),
        
        # Deactivation
        sa.Column('demoted_at', sa.DateTime, nullable=True),
        sa.Column('demoted_by', sa.String(100), nullable=True),
        sa.Column('demotion_reason', sa.String(500)),
        
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
        
        sa.UniqueConstraint('definition_id', 'version', name='uq_model_version'),
        sa.Index('idx_model_version_status', 'status'),
        sa.Index('idx_model_version_trained_at', 'trained_at'),
        sa.Index('idx_model_version_approved', 'approved_at'),
    )
    
    # Forecasts table (predictions made by models)
    op.create_table(
        'forecasts',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('prediction_id', sa.String(50), nullable=False, unique=True, index=True),
        
        # Instrument reference
        sa.Column('instrument_id', sa.Integer, nullable=False, index=True),
        sa.Column('symbol', sa.String(20), nullable=False, index=True),
        
        # Model reference
        sa.Column('model_version_id', sa.Integer, sa.ForeignKey('model_versions.id'), nullable=True),
        sa.Column('ensemble_model_ids', postgresql.ARRAY(sa.Integer), nullable=True),  # Models in ensemble
        
        # Forecast metadata
        sa.Column('horizon', sa.String(20), nullable=False),  # '1d', '5d', etc
        sa.Column('forecast_timestamp', sa.DateTime, nullable=False, index=True),
        sa.Column('market_timestamp', sa.DateTime, nullable=False),  # When the forecast applies to
        
        # Signal
        sa.Column('signal', sa.String(50), nullable=False),  # 'bullish_research_signal', 'bearish_research_signal', 'neutral'
        sa.Column('signal_confidence', sa.Float),  # 0-1 range
        
        # Probabilities
        sa.Column('prob_down', sa.Float, nullable=False),
        sa.Column('prob_neutral', sa.Float, nullable=False),
        sa.Column('prob_up', sa.Float, nullable=False),
        
        # Price targets
        sa.Column('price_target_low', sa.Float),
        sa.Column('price_target_high', sa.Float),
        
        # Market context
        sa.Column('market_price_at_forecast', sa.Float, nullable=False),
        sa.Column('market_price_at_expiry', sa.Float, nullable=True),  # Filled after expiry
        
        # Features snapshot (for reproducibility)
        sa.Column('features_snapshot', postgresql.JSONB),
        sa.Column('model_inputs', postgresql.JSONB),
        
        # Explanation
        sa.Column('explanation_factors', postgresql.JSONB),
        sa.Column('model_agreement_pct', sa.Float),
        
        # Tracking
        sa.Column('expiry_at', sa.DateTime, nullable=False, index=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now(), index=True),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
        
        sa.ForeignKeyConstraint(['instrument_id'], ['instruments.id'], name='fk_forecast_instrument'),
        sa.Index('idx_forecast_symbol_time', 'symbol', 'forecast_timestamp'),
        sa.Index('idx_forecast_expiry', 'expiry_at'),
        sa.Index('idx_forecast_model', 'model_version_id'),
    )
    
    # Forecast outcomes (actual results)
    op.create_table(
        'forecast_outcomes',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('forecast_id', sa.Integer, sa.ForeignKey('forecasts.id'), nullable=False, unique=True),
        
        # Actual market data
        sa.Column('actual_close_price', sa.Float, nullable=False),
        sa.Column('actual_high_price', sa.Float),
        sa.Column('actual_low_price', sa.Float),
        sa.Column('actual_volume', sa.BigInteger),
        
        # Direction/magnitude
        sa.Column('actual_direction', sa.String(10), nullable=False),  # 'up', 'neutral', 'down'
        sa.Column('actual_return_pct', sa.Float, nullable=False),
        sa.Column('actual_return_abs', sa.Float),
        
        # Hit/miss
        sa.Column('direction_correct', sa.Boolean, nullable=False),
        sa.Column('magnitude_error_pct', sa.Float),  # |predicted_move - actual_move| / actual_move
        
        # Probability evaluation
        sa.Column('log_loss', sa.Float),  # Cross-entropy loss
        sa.Column('brier_score', sa.Float),  # MSE of probabilities
        
        # Tracking
        sa.Column('evaluated_at', sa.DateTime, nullable=False, index=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        
        sa.Index('idx_outcome_forecast', 'forecast_id'),
        sa.Index('idx_outcome_evaluated', 'evaluated_at'),
    )
    
    # Model metrics (performance tracking)
    op.create_table(
        'model_metrics',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('model_version_id', sa.Integer, sa.ForeignKey('model_versions.id'), nullable=False, index=True),
        
        # Metric identity
        sa.Column('metric_name', sa.String(100), nullable=False),  # 'accuracy', 'sharpe_ratio', 'max_drawdown', etc
        sa.Column('metric_value', sa.Float, nullable=False),
        
        # Context
        sa.Column('evaluation_period_start', sa.DateTime),
        sa.Column('evaluation_period_end', sa.DateTime),
        sa.Column('sample_count', sa.Integer),  # Number of predictions
        
        # Confidence intervals
        sa.Column('p5_percentile', sa.Float),
        sa.Column('p25_percentile', sa.Float),
        sa.Column('p75_percentile', sa.Float),
        sa.Column('p95_percentile', sa.Float),
        
        # Metadata
        sa.Column('metadata', postgresql.JSONB),
        sa.Column('calculated_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        
        sa.Index('idx_model_metrics_name', 'model_version_id', 'metric_name'),
        sa.Index('idx_model_metrics_time', 'calculated_at'),
    )
    
    # Model drift events (for drift detection & retraining)
    op.create_table(
        'model_drift_events',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('model_version_id', sa.Integer, sa.ForeignKey('model_versions.id'), nullable=False),
        
        # Drift detection
        sa.Column('drift_type', sa.String(50), nullable=False),  # 'data_drift', 'concept_drift', 'prediction_drift'
        sa.Column('drift_score', sa.Float, nullable=False),  # 0-1 range
        sa.Column('drift_severity', sa.String(20), nullable=False),  # 'low', 'medium', 'high', 'critical'
        
        # Details
        sa.Column('drift_description', sa.Text),
        sa.Column('affected_features', postgresql.ARRAY(sa.String(100)), nullable=True),
        sa.Column('drift_metrics', postgresql.JSONB),
        
        # Action
        sa.Column('action_taken', sa.String(100)),  # 'none', 'retrain_scheduled', 'demoted', etc
        sa.Column('action_details', postgresql.JSONB),
        
        # Tracking
        sa.Column('detected_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('resolved_at', sa.DateTime, nullable=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        
        sa.Index('idx_drift_model_time', 'model_version_id', 'detected_at'),
        sa.Index('idx_drift_severity', 'drift_severity'),
    )
    
    # Model retraining jobs
    op.create_table(
        'model_retraining_jobs',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('model_definition_id', sa.Integer, sa.ForeignKey('model_definitions.id'), nullable=False),
        
        # Job metadata
        sa.Column('trigger_reason', sa.String(500), nullable=False),  # 'drift_detected', 'scheduled', 'manual'
        sa.Column('status', sa.String(50), nullable=False),  # 'pending', 'running', 'completed', 'failed'
        
        # Training data
        sa.Column('training_data_rows', sa.Integer),
        sa.Column('training_window_start', sa.DateTime),
        sa.Column('training_window_end', sa.DateTime),
        
        # Result
        sa.Column('result_model_version_id', sa.Integer, sa.ForeignKey('model_versions.id'), nullable=True),
        sa.Column('result_metrics', postgresql.JSONB),
        sa.Column('result_improvement_pct', sa.Float),
        
        # Logs
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('logs', sa.Text),
        
        # Tracking
        sa.Column('started_at', sa.DateTime),
        sa.Column('completed_at', sa.DateTime, nullable=True),
        sa.Column('scheduled_for', sa.DateTime),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        
        sa.Index('idx_retrain_status', 'status'),
        sa.Index('idx_retrain_scheduled', 'scheduled_for'),
    )
    
    print("✓ Phase 2 ML schema created")


def downgrade():
    """Drop Phase 2 ML schema."""
    
    tables = [
        'model_retraining_jobs',
        'model_drift_events',
        'model_metrics',
        'forecast_outcomes',
        'forecasts',
        'model_versions',
        'model_definitions',
    ]
    
    for table in tables:
        op.drop_table(table, if_exists=True)
    
    print("✓ Phase 2 ML schema dropped")
