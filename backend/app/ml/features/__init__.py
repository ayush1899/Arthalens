"""ML Features module - Feature engineering, selection, and catalog."""

# Import from the old features_legacy.py file for backward compatibility
from app.ml.features_legacy import (
    FeatureMatrix,
    make_labels,
    build_features,
    make_open_gap_labels,
    FEATURE_NAMES,
)

# Import from the new features subpackage
from app.ml.features.feature_selection import (
    FeatureScore,
    FeatureSelector,
)
from app.ml.features.feature_catalog import (
    FeatureCatalog,
    FeatureDefinition,
    FeatureStatus,
)
from app.ml.features.extended_features import (
    compute_derivative_features,
    compute_price_action_patterns,
    compute_volatility_surface_features,
    compute_order_flow_features,
    compute_cross_asset_features,
)

__all__ = [
    "FeatureMatrix",
    "make_labels",
    "make_open_gap_labels",
    "build_features",
    "FEATURE_NAMES",
    "FeatureScore",
    "FeatureSelector",
    "FeatureCatalog",
    "FeatureDefinition",
    "FeatureStatus",
    "compute_derivative_features",
    "compute_price_action_patterns",
    "compute_volatility_surface_features",
    "compute_order_flow_features",
    "compute_cross_asset_features",
]
