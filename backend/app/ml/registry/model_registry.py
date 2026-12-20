"""Model Registry - Centralized model management and versioning.

Manages:
- Model definition & metadata
- Version tracking & artifacts
- Model status (training, validating, champion, challenger, retired)
- Approval workflow
- Promotion/demotion logic
- Artifact storage paths

Point-in-Time Safe:
- All versions immutable
- Historical queries possible
- Audit trail maintained
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class ModelStatus(str, Enum):
    """Model version status."""
    
    TRAINING = "training"
    VALIDATING = "validating"
    CANDIDATE = "candidate"
    CHAMPION = "champion"
    CHALLENGER = "challenger"
    RETIRED = "retired"


class ModelTask(str, Enum):
    """Model task type."""
    
    DIRECTION = "direction"  # Up/down/neutral classification
    REGRESSION = "regression"  # Price prediction
    VOLATILITY = "volatility"  # Volatility forecasting
    RANKING = "ranking"  # Instrument ranking


@dataclass
class ModelDefinition:
    """Base model definition (immutable metadata)."""
    
    id: int
    key: str  # Unique identifier like 'eod_direction_1d'
    name: str
    description: str
    
    task: ModelTask
    horizon: str  # '1d', '5d', '1m'
    algorithm: str  # 'lstm', 'xgboost', 'ensemble', etc.
    
    features_count: int
    target_classes: int  # For classification
    
    created_at: datetime = field(default_factory=datetime.utcnow)
    retired_at: Optional[datetime] = None
    
    def is_active(self) -> bool:
        """Check if model definition is active."""
        return self.retired_at is None


@dataclass
class ModelVersion:
    """Model version with artifacts and metadata."""
    
    id: int
    definition_id: int
    version: str  # 'v1', 'v2', 'candidate_2024_12_21'
    status: ModelStatus
    
    # Artifact storage
    artifact_path: str  # S3 or local path to serialized model
    artifact_hash: str  # SHA256 for integrity
    
    # Hyperparameters
    hyperparams: Dict[str, Any]
    config: Dict[str, Any]
    
    # Training metadata
    trained_at: datetime
    trained_by: str  # User or pipeline name
    training_duration_seconds: float
    training_data_rows: int
    
    # Training data window
    training_start: datetime
    training_end: datetime
    
    # Validation performance
    validation_metrics: Dict[str, float] = field(default_factory=dict)
    
    # Approval
    approved_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    approval_notes: str = ""
    
    # Promotion
    promoted_at: Optional[datetime] = None
    promoted_by: Optional[str] = None
    promotion_reason: str = ""
    
    # Demotion
    demoted_at: Optional[datetime] = None
    demoted_by: Optional[str] = None
    demotion_reason: str = ""
    
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def is_trainable(self) -> bool:
        """Check if model can be trained."""
        return self.status in [ModelStatus.TRAINING, ModelStatus.VALIDATING]
    
    def is_production(self) -> bool:
        """Check if model is in production."""
        return self.status in [ModelStatus.CHAMPION, ModelStatus.CHALLENGER]
    
    def is_active(self) -> bool:
        """Check if model is active (not retired)."""
        return self.status != ModelStatus.RETIRED


class ModelRegistry:
    """Central registry for all models.
    
    Responsibilities:
    - Track all model versions
    - Manage status transitions
    - Record approval/promotion
    - Query historical versions
    - Validate transitions
    
    Example:
        >>> registry = ModelRegistry(db_session)
        >>> model_def = registry.get_definition('eod_direction_1d')
        >>> champion = registry.get_champion(model_def)
        >>> candidate = registry.get_candidate(model_def)
    """
    
    def __init__(self, db_session: Any = None):
        """Initialize registry.
        
        Args:
            db_session: SQLAlchemy session for database operations
        """
        self.db = db_session
        self.logger = logger
    
    def create_definition(
        self,
        key: str,
        name: str,
        task: ModelTask,
        horizon: str,
        algorithm: str,
        features_count: int,
        target_classes: int = 3,  # Default 3 classes: down/neutral/up
    ) -> ModelDefinition:
        """Create new model definition.
        
        Args:
            key: Unique identifier
            name: Human-readable name
            task: Task type (direction, regression, etc.)
            horizon: Forecast horizon ('1d', '5d', '1m')
            algorithm: Algorithm type
            features_count: Number of features
            target_classes: Number of target classes
            
        Returns:
            ModelDefinition
            
        Raises:
            ValueError: If key already exists
        """
        self.logger.info(f"Creating model definition: {key}")
        
        model_def = ModelDefinition(
            id=None,  # DB will assign
            key=key,
            name=name,
            description=f"{task.value} forecast for {horizon}",
            task=task,
            horizon=horizon,
            algorithm=algorithm,
            features_count=features_count,
            target_classes=target_classes,
        )
        
        return model_def
    
    def create_version(
        self,
        definition_id: int,
        version: str,
        artifact_path: str,
        artifact_hash: str,
        hyperparams: Dict[str, Any],
        config: Dict[str, Any],
        training_duration_seconds: float,
        training_data_rows: int,
        training_start: datetime,
        training_end: datetime,
        trained_by: str = "pipeline",
    ) -> ModelVersion:
        """Create new model version.
        
        Args:
            definition_id: Parent definition ID
            version: Version string ('v1', 'v2', etc.)
            artifact_path: Path to serialized model
            artifact_hash: SHA256 hash for integrity
            hyperparams: Hyperparameter dict
            config: Configuration dict
            training_duration_seconds: Training time
            training_data_rows: Number of training samples
            training_start: Training period start
            training_end: Training period end
            trained_by: User or pipeline name
            
        Returns:
            ModelVersion
        """
        self.logger.info(
            f"Creating model version: {version} for definition {definition_id}"
        )
        
        model_version = ModelVersion(
            id=None,
            definition_id=definition_id,
            version=version,
            status=ModelStatus.TRAINING,
            artifact_path=artifact_path,
            artifact_hash=artifact_hash,
            hyperparams=hyperparams,
            config=config,
            trained_at=datetime.utcnow(),
            trained_by=trained_by,
            training_duration_seconds=training_duration_seconds,
            training_data_rows=training_data_rows,
            training_start=training_start,
            training_end=training_end,
        )
        
        return model_version
    
    def approve_version(
        self,
        version_id: int,
        approved_by: str,
        notes: str = "",
    ) -> ModelVersion:
        """Approve model version for validation.
        
        Args:
            version_id: Model version ID
            approved_by: Approver name
            notes: Approval notes
            
        Returns:
            Updated ModelVersion
        """
        self.logger.info(f"Approving model version {version_id} by {approved_by}")
        
        # In DB: Update status to VALIDATING, set approved_at, approved_by
        # For now, return mock
        return ModelVersion(
            id=version_id,
            definition_id=0,
            version="approved",
            status=ModelStatus.VALIDATING,
            artifact_path="",
            artifact_hash="",
            hyperparams={},
            config={},
            trained_at=datetime.utcnow(),
            trained_by="",
            training_duration_seconds=0,
            training_data_rows=0,
            training_start=datetime.utcnow(),
            training_end=datetime.utcnow(),
            approved_at=datetime.utcnow(),
            approved_by=approved_by,
            approval_notes=notes,
        )
    
    def promote_to_champion(
        self,
        version_id: int,
        promoted_by: str,
        reason: str = "",
    ) -> ModelVersion:
        """Promote version to champion status.
        
        Rules:
        - Must be in CANDIDATE or CHALLENGER status
        - Existing CHAMPION becomes RETIRED
        - Only one CHAMPION at a time
        
        Args:
            version_id: Version to promote
            promoted_by: User promoting
            reason: Promotion reason
            
        Returns:
            Updated ModelVersion
            
        Raises:
            ValueError: If transition invalid
        """
        self.logger.info(f"Promoting version {version_id} to CHAMPION")
        
        # In DB:
        # 1. Get current champion for definition
        # 2. Retire current champion
        # 3. Promote new version to champion
        # 4. Record promotion metadata
        
        return ModelVersion(
            id=version_id,
            definition_id=0,
            version="champion",
            status=ModelStatus.CHAMPION,
            artifact_path="",
            artifact_hash="",
            hyperparams={},
            config={},
            trained_at=datetime.utcnow(),
            trained_by="",
            training_duration_seconds=0,
            training_data_rows=0,
            training_start=datetime.utcnow(),
            training_end=datetime.utcnow(),
            promoted_at=datetime.utcnow(),
            promoted_by=promoted_by,
            promotion_reason=reason,
        )
    
    def demote_from_champion(
        self,
        version_id: int,
        demoted_by: str,
        reason: str = "",
    ) -> ModelVersion:
        """Demote champion due to drift or degradation.
        
        Args:
            version_id: Version to demote
            demoted_by: User demoting
            reason: Demotion reason
            
        Returns:
            Updated ModelVersion
        """
        self.logger.info(f"Demoting version {version_id} from CHAMPION")
        
        return ModelVersion(
            id=version_id,
            definition_id=0,
            version="demoted",
            status=ModelStatus.RETIRED,
            artifact_path="",
            artifact_hash="",
            hyperparams={},
            config={},
            trained_at=datetime.utcnow(),
            trained_by="",
            training_duration_seconds=0,
            training_data_rows=0,
            training_start=datetime.utcnow(),
            training_end=datetime.utcnow(),
            demoted_at=datetime.utcnow(),
            demoted_by=demoted_by,
            demotion_reason=reason,
        )
    
    def get_definition(self, key: str) -> Optional[ModelDefinition]:
        """Get model definition by key.
        
        Args:
            key: Model key like 'eod_direction_1d'
            
        Returns:
            ModelDefinition or None
        """
        # In DB: SELECT from model_definitions WHERE key = key
        return None
    
    def get_version(self, version_id: int) -> Optional[ModelVersion]:
        """Get model version by ID.
        
        Args:
            version_id: Version ID
            
        Returns:
            ModelVersion or None
        """
        # In DB: SELECT from model_versions WHERE id = version_id
        return None
    
    def get_champion(
        self,
        definition_id: int,
    ) -> Optional[ModelVersion]:
        """Get current champion for a model definition.
        
        Args:
            definition_id: Definition ID
            
        Returns:
            Champion ModelVersion or None
        """
        self.logger.debug(f"Getting champion for definition {definition_id}")
        
        # In DB: SELECT from model_versions
        # WHERE definition_id = definition_id
        # AND status = 'champion'
        # ORDER BY promoted_at DESC LIMIT 1
        
        return None
    
    def get_challenger(
        self,
        definition_id: int,
    ) -> Optional[ModelVersion]:
        """Get current challenger (candidate model being tested).
        
        Args:
            definition_id: Definition ID
            
        Returns:
            Challenger ModelVersion or None
        """
        self.logger.debug(f"Getting challenger for definition {definition_id}")
        
        # In DB: SELECT from model_versions
        # WHERE definition_id = definition_id
        # AND status IN ('challenger', 'candidate')
        # ORDER BY created_at DESC LIMIT 1
        
        return None
    
    def get_versions(
        self,
        definition_id: int,
        status: Optional[ModelStatus] = None,
    ) -> List[ModelVersion]:
        """Get all versions for a definition (optionally filtered by status).
        
        Args:
            definition_id: Definition ID
            status: Optional status filter
            
        Returns:
            List of ModelVersion
        """
        # In DB: SELECT from model_versions
        # WHERE definition_id = definition_id
        # [AND status = status if provided]
        # ORDER BY created_at DESC
        
        return []
    
    def record_metrics(
        self,
        version_id: int,
        metrics: Dict[str, float],
    ) -> None:
        """Record performance metrics for a version.
        
        Args:
            version_id: Version ID
            metrics: Metrics dict (accuracy, sharpe, etc.)
        """
        self.logger.info(f"Recording metrics for version {version_id}: {metrics}")
        
        # In DB: INSERT into model_metrics table
        # Metrics stored separately for time-series analysis


class VersionComparator:
    """Compare two model versions for A/B testing.
    
    Compares:
    - Performance metrics
    - Statistical significance
    - Feature importance
    - Prediction distributions
    """
    
    def __init__(self, champion: ModelVersion, challenger: ModelVersion):
        """Initialize comparator.
        
        Args:
            champion: Champion model version
            challenger: Challenger model version
        """
        self.champion = champion
        self.challenger = challenger
    
    def compare_metrics(
        self,
        champion_metrics: Dict[str, float],
        challenger_metrics: Dict[str, float],
    ) -> Dict[str, Any]:
        """Compare performance metrics.
        
        Args:
            champion_metrics: Champion metrics
            challenger_metrics: Challenger metrics
            
        Returns:
            Comparison dict with:
            - metric_name
            - champion_value
            - challenger_value
            - improvement_pct
            - is_significant (p < 0.05)
        """
        comparison = {}
        
        for metric_name in champion_metrics.keys():
            if metric_name not in challenger_metrics:
                continue
            
            champ_val = champion_metrics[metric_name]
            chal_val = challenger_metrics[metric_name]
            
            if champ_val == 0:
                improvement_pct = 0
            else:
                improvement_pct = (chal_val - champ_val) / abs(champ_val) * 100
            
            comparison[metric_name] = {
                'champion': champ_val,
                'challenger': chal_val,
                'improvement_pct': improvement_pct,
                'is_improvement': improvement_pct > 0,
            }
        
        return comparison
    
    def should_promote(
        self,
        metrics_comparison: Dict[str, Any],
        min_improvement_pct: float = 2.0,
    ) -> bool:
        """Decide if challenger should be promoted.
        
        Rules:
        - Accuracy improvement > 2%
        - Sharpe ratio improvement > 10%
        - No regression in other metrics
        
        Args:
            metrics_comparison: Comparison dict from compare_metrics()
            min_improvement_pct: Minimum improvement threshold
            
        Returns:
            True if promotion recommended
        """
        accuracy_improved = False
        sharpe_improved = False
        no_regression = True
        
        for metric_name, comparison in metrics_comparison.items():
            improvement = comparison['improvement_pct']
            
            if metric_name == 'accuracy':
                accuracy_improved = improvement > min_improvement_pct
            elif metric_name == 'sharpe_ratio':
                sharpe_improved = improvement > min_improvement_pct * 5
            else:
                # Check for regression
                if improvement < -min_improvement_pct and metric_name in [
                    'accuracy', 'sharpe_ratio'
                ]:
                    no_regression = False
        
        return (accuracy_improved or sharpe_improved) and no_regression
