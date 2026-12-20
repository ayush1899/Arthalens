"""Feature Catalog - Manage, version, and document all features.

Maintains:
- Feature definitions with formulas
- Version history
- Lineage (which features depend on which)
- Usage statistics
- Documentation
- Quality metrics

Point-in-Time Safe:
- Version tracking prevents accidental misuse
- Lineage prevents circular dependencies
- Quality metrics catch degradation
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


class FeatureStatus(str, Enum):
    """Feature status in lifecycle."""
    
    EXPERIMENTAL = "experimental"  # New, not yet validated
    VALIDATED = "validated"  # Passed quality checks
    PRODUCTION = "production"  # In production use
    DEPRECATED = "deprecated"  # Marked for removal
    RETIRED = "retired"  # No longer used


@dataclass
class FeatureDefinition:
    """Definition of a single feature."""
    
    name: str  # Unique identifier (e.g., 'rsi_14')
    version: str  # Version (e.g., 'v1', 'v2')
    display_name: str  # Human-readable name (e.g., 'RSI 14-Period')
    
    description: str  # What the feature measures
    formula: str  # Mathematical formula or computation
    
    # Type information
    input_fields: List[str]  # Required input columns (e.g., ['close', 'volume'])
    category: str  # 'technical', 'fundamental', 'macro'
    
    # Metadata with defaults
    output_type: str = "float"  # 'float', 'int', 'boolean'
    value_range: tuple = field(default_factory=lambda: (0, 1))  # Min and max expected values
    source_system: str = "internal"  # 'internal', 'external', 'derived'
    
    # Quality metrics
    null_percentage: float = 0.0  # % of null values
    outlier_percentage: float = 0.0  # % of outliers
    quality_score: float = 0.5  # Quality score (0-1)
    
    # Dependencies
    depends_on: List[str] = field(default_factory=list)  # Other features used
    
    # Status
    status: FeatureStatus = FeatureStatus.EXPERIMENTAL
    
    # Lifecycle
    created_at: datetime = field(default_factory=datetime.utcnow)
    deprecated_at: Optional[datetime] = None
    
    # Documentation
    created_by: str = "system"
    documentation_url: str = ""
    examples: List[str] = field(default_factory=list)
    
    def __hash__(self):
        return hash((self.name, self.version))
    
    def __eq__(self, other):
        if not isinstance(other, FeatureDefinition):
            return False
        return self.name == other.name and self.version == other.version
    
    def is_active(self) -> bool:
        """Check if feature is active."""
        return self.status in [
            FeatureStatus.VALIDATED,
            FeatureStatus.PRODUCTION,
        ]


@dataclass
class FeatureDependency:
    """Tracks dependency between features."""
    
    source: str  # Feature that depends on another
    target: str  # Feature being depended on
    dependency_type: str  # 'direct' or 'indirect'
    created_at: datetime = field(default_factory=datetime.utcnow)


class FeatureCatalog:
    """Catalog of all features in the system.
    
    Responsibilities:
    - Register new features
    - Version features
    - Track dependencies
    - Validate lineage (no cycles)
    - Generate documentation
    - Track usage statistics
    
    Example:
        >>> catalog = FeatureCatalog()
        >>> feature = FeatureDefinition(
        ...     name='rsi_14',
        ...     version='v1',
        ...     formula='100 - 100/(1 + RS)',
        ...     input_fields=['close'],
        ... )
        >>> catalog.register(feature)
        >>> active = catalog.get_active_features()
    """
    
    def __init__(self):
        """Initialize catalog."""
        self.logger = logger
        self.features: Dict[str, List[FeatureDefinition]] = {}  # name -> versions
        self.dependencies: List[FeatureDependency] = []
        self.usage_stats: Dict[str, Dict[str, Any]] = {}  # Feature usage tracking
    
    def register(
        self,
        feature: FeatureDefinition,
    ) -> None:
        """Register a new feature or version.
        
        Args:
            feature: FeatureDefinition to register
            
        Raises:
            ValueError: If feature name/version invalid or cycle detected
        """
        # Validate inputs
        if not feature.name or not feature.version:
            raise ValueError("Feature name and version required")
        
        # Check for circular dependencies
        if self._has_cycle(feature):
            raise ValueError(
                f"Feature {feature.name} has circular dependency"
            )
        
        # Register
        if feature.name not in self.features:
            self.features[feature.name] = []
        
        self.features[feature.name].append(feature)
        
        # Initialize usage stats
        self.usage_stats[f"{feature.name}:{feature.version}"] = {
            'times_used': 0,
            'last_used': None,
            'errors': 0,
            'mean_value': 0.0,
            'std_dev': 0.0,
        }
        
        self.logger.info(
            f"Registered feature: {feature.name}/{feature.version} "
            f"({feature.status.value})"
        )
        
        # Register dependencies
        for dependency_name in feature.depends_on:
            dep = FeatureDependency(
                source=feature.name,
                target=dependency_name,
                dependency_type='direct',
            )
            self.dependencies.append(dep)
    
    def get_feature(
        self,
        name: str,
        version: Optional[str] = None,
    ) -> Optional[FeatureDefinition]:
        """Get feature by name and optional version.
        
        Args:
            name: Feature name
            version: Optional version (default: latest)
            
        Returns:
            FeatureDefinition or None
        """
        if name not in self.features:
            return None
        
        versions = self.features[name]
        
        if version is None:
            # Return latest version
            return versions[-1]
        else:
            # Return specific version
            for v in versions:
                if v.version == version:
                    return v
            return None
    
    def get_active_features(self) -> List[FeatureDefinition]:
        """Get all active features (latest version only).
        
        Returns:
            List of active FeatureDefinition
        """
        active = []
        for name, versions in self.features.items():
            latest = versions[-1]
            if latest.is_active():
                active.append(latest)
        
        return active
    
    def get_by_category(self, category: str) -> List[FeatureDefinition]:
        """Get features by category.
        
        Args:
            category: Category name
            
        Returns:
            List of FeatureDefinition
        """
        return [
            v for versions in self.features.values()
            for v in versions
            if v.category == category and v.is_active()
        ]
    
    def deprecate_feature(
        self,
        name: str,
        reason: str = "",
    ) -> None:
        """Mark feature as deprecated.
        
        Args:
            name: Feature name
            reason: Deprecation reason
        """
        if name not in self.features:
            raise ValueError(f"Feature not found: {name}")
        
        latest = self.features[name][-1]
        latest.status = FeatureStatus.DEPRECATED
        latest.deprecated_at = datetime.utcnow()
        
        self.logger.info(f"Deprecated feature: {name} - {reason}")
    
    def promote_to_production(
        self,
        name: str,
        version: str,
    ) -> None:
        """Promote feature version to production.
        
        Args:
            name: Feature name
            version: Version to promote
            
        Raises:
            ValueError: If feature not found
        """
        feature = self.get_feature(name, version)
        
        if feature is None:
            raise ValueError(f"Feature not found: {name}/{version}")
        
        feature.status = FeatureStatus.PRODUCTION
        
        self.logger.info(f"Promoted to production: {name}/{version}")
    
    def get_lineage(self, feature_name: str) -> Dict[str, Any]:
        """Get complete feature lineage (depends on and dependents).
        
        Args:
            feature_name: Feature name
            
        Returns:
            Dict with 'dependencies' and 'dependents'
        """
        # Find all dependencies
        dependencies = set()
        stack = [feature_name]
        
        while stack:
            current = stack.pop()
            for dep in self.dependencies:
                if dep.source == current:
                    dependencies.add(dep.target)
                    stack.append(dep.target)
        
        # Find all dependents
        dependents = set()
        stack = [feature_name]
        
        while stack:
            current = stack.pop()
            for dep in self.dependencies:
                if dep.target == current:
                    dependents.add(dep.source)
                    stack.append(dep.source)
        
        return {
            'dependencies': list(dependencies),
            'dependents': list(dependents),
        }
    
    def _has_cycle(self, feature: FeatureDefinition) -> bool:
        """Check if adding feature would create cycle.
        
        Args:
            feature: Feature to check
            
        Returns:
            True if would create cycle
        """
        visited = set()
        stack = feature.depends_on.copy()
        
        while stack:
            current = stack.pop()
            
            if current == feature.name:
                return True  # Cycle detected
            
            if current in visited:
                continue
            
            visited.add(current)
            
            # Find dependencies of current
            current_feature = self.get_feature(current)
            if current_feature:
                stack.extend(current_feature.depends_on)
        
        return False
    
    def generate_documentation(self) -> str:
        """Generate markdown documentation of all features.
        
        Returns:
            Markdown documentation
        """
        doc = "# Feature Catalog\n\n"
        
        # Group by category
        categories = set()
        for versions in self.features.values():
            for v in versions:
                if v.is_active():
                    categories.add(v.category)
        
        for category in sorted(categories):
            doc += f"## {category.upper()}\n\n"
            
            features = self.get_by_category(category)
            for feature in sorted(features, key=lambda f: f.name):
                doc += f"### {feature.display_name}\n\n"
                doc += f"**Name:** `{feature.name}`\n\n"
                doc += f"**Formula:** {feature.formula}\n\n"
                doc += f"**Description:** {feature.description}\n\n"
                doc += f"**Type:** {feature.output_type}\n"
                doc += f"**Range:** {feature.value_range[0]}-{feature.value_range[1]}\n\n"
                
                if feature.depends_on:
                    doc += f"**Dependencies:** {', '.join(feature.depends_on)}\n\n"
                
                if feature.examples:
                    doc += f"**Examples:**\n"
                    for example in feature.examples:
                        doc += f"- {example}\n"
                    doc += "\n"
        
        return doc
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get catalog statistics.
        
        Returns:
            Dict with statistics
        """
        all_features = [
            v for versions in self.features.values()
            for v in versions
        ]
        
        active_features = [f for f in all_features if f.is_active()]
        
        # Count by category
        by_category = {}
        for feature in active_features:
            by_category.setdefault(feature.category, 0)
            by_category[feature.category] += 1
        
        # Count by status
        by_status = {}
        for feature in all_features:
            by_status.setdefault(feature.status.value, 0)
            by_status[feature.status.value] += 1
        
        return {
            'total_features': len(all_features),
            'active_features': len(active_features),
            'by_category': by_category,
            'by_status': by_status,
            'total_dependencies': len(self.dependencies),
        }
    
    def record_usage(
        self,
        feature_name: str,
        version: str,
        mean_value: float = 0.0,
        std_dev: float = 0.0,
        errors: int = 0,
    ) -> None:
        """Record feature usage statistics.
        
        Args:
            feature_name: Feature name
            version: Feature version
            mean_value: Mean value used
            std_dev: Standard deviation
            errors: Number of errors
        """
        key = f"{feature_name}:{version}"
        
        if key in self.usage_stats:
            stats = self.usage_stats[key]
            stats['times_used'] += 1
            stats['last_used'] = datetime.utcnow()
            stats['mean_value'] = mean_value
            stats['std_dev'] = std_dev
            stats['errors'] += errors


# Pre-defined feature catalog template
def create_default_catalog() -> FeatureCatalog:
    """Create catalog with default technical indicators.
    
    Returns:
        FeatureCatalog with common features
    """
    catalog = FeatureCatalog()
    
    # Technical indicators
    technical_features = [
        FeatureDefinition(
            name='rsi_14',
            version='v1',
            display_name='RSI 14-Period',
            description='Relative Strength Index over 14 periods',
            formula='100 - 100/(1 + RS) where RS = avg_up / avg_down',
            input_fields=['close'],
            output_type='float',
            value_range=(0, 100),
            category='technical',
            source_system='internal',
            status=FeatureStatus.PRODUCTION,
        ),
        FeatureDefinition(
            name='macd',
            version='v1',
            display_name='MACD',
            description='Moving Average Convergence Divergence',
            formula='EMA12 - EMA26',
            input_fields=['close'],
            output_type='float',
            value_range=(-100, 100),
            category='technical',
            source_system='internal',
            depends_on=['ema_12', 'ema_26'],
            status=FeatureStatus.PRODUCTION,
        ),
        FeatureDefinition(
            name='bollinger_bands_width',
            version='v1',
            display_name='Bollinger Bands Width',
            description='Distance between upper and lower Bollinger Bands',
            formula='(Upper Band - Lower Band) / Middle Band',
            input_fields=['close'],
            output_type='float',
            value_range=(0, 1),
            category='technical',
            source_system='internal',
            status=FeatureStatus.PRODUCTION,
        ),
    ]
    
    for feature in technical_features:
        try:
            catalog.register(feature)
        except ValueError as e:
            logger.warning(f"Could not register feature: {e}")
    
    return catalog
