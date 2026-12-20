"""Feature Selection - Automated feature ranking and selection.

Implements:
- Correlation analysis (Pearson, Spearman, Kendall)
- VIF (Variance Inflation Factor) calculation
- Mutual Information scoring
- Permutation importance (from trained models)
- Feature stability analysis
- Recursive feature elimination

Methods combine multiple approaches for robust feature selection.
Point-in-time safe: No future data used for selection.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class FeatureScore:
    """Score for a single feature across multiple metrics."""
    
    feature_name: str
    
    # Correlation metrics (0-1, higher is more important)
    pearson_correlation: float = 0.0
    spearman_rank: float = 0.0
    kendall_tau: float = 0.0
    
    # Information metrics (0-1, higher is more important)
    mutual_information: float = 0.0
    
    # Stability metrics (0-1, higher is more stable)
    feature_stability: float = 0.0  # Variance consistency over time
    
    # Model-based metrics
    permutation_importance: float = 0.0  # From trained model
    shap_importance: float = 0.0  # From SHAP values
    
    # Multicollinearity
    vif_score: float = 0.0  # Variance inflation factor
    
    # Composite score (weighted average)
    composite_score: float = 0.0
    
    # Rank (lower is better)
    rank: int = 0
    
    # Category
    category: str = "unknown"  # technical, fundamental, macro
    
    def __lt__(self, other: FeatureScore) -> bool:
        """Compare by composite score (descending)."""
        return self.composite_score > other.composite_score


class FeatureSelector:
    """Selects most important features using multiple methods.
    
    Workflow:
    1. Calculate correlation-based scores
    2. Calculate information-based scores
    3. Calculate model-based scores
    4. Calculate stability scores
    5. Combine into composite score
    6. Rank features
    7. Select top N or threshold-based
    
    Example:
        >>> selector = FeatureSelector()
        >>> scores = selector.analyze_features(X, y, model)
        >>> selected = selector.select_top_k(scores, k=20)
    """
    
    def __init__(self):
        """Initialize feature selector."""
        self.logger = logger
    
    def analyze_features(
        self,
        X: np.ndarray,
        y: np.ndarray,
        feature_names: List[str],
        model: Optional[Any] = None,
        lookback_window: int = 252,
    ) -> List[FeatureScore]:
        """Analyze all features and return scores.
        
        Args:
            X: Feature matrix, shape (n_samples, n_features)
            y: Target labels, shape (n_samples,)
            feature_names: List of feature names
            model: Optional trained model for importance
            lookback_window: Window size for stability analysis
            
        Returns:
            List of FeatureScore sorted by importance
        """
        self.logger.info(f"Analyzing {X.shape[1]} features")
        
        scores = []
        
        for i, feature_name in enumerate(feature_names):
            feature_values = X[:, i]
            
            score = FeatureScore(feature_name=feature_name)
            
            # Correlation-based scores
            score.pearson_correlation = self._pearson_correlation(feature_values, y)
            score.spearman_rank = self._spearman_rank(feature_values, y)
            score.kendall_tau = self._kendall_tau(feature_values, y)
            
            # Information-based scores
            score.mutual_information = self._mutual_information(feature_values, y)
            
            # Stability scores
            score.feature_stability = self._feature_stability(
                feature_values,
                lookback_window=lookback_window,
            )
            
            # Model-based scores
            if model is not None:
                score.permutation_importance = self._permutation_importance(
                    model, X, y, i
                )
            
            # Multicollinearity
            score.vif_score = self._vif_score(X, i)
            
            # Determine category
            score.category = self._determine_category(feature_name)
            
            # Composite score (weighted average)
            score.composite_score = self._composite_score(score)
            
            scores.append(score)
        
        # Sort by composite score (descending)
        scores.sort()
        
        # Assign ranks
        for rank, score in enumerate(scores, 1):
            score.rank = rank
        
        self.logger.info(
            f"Top 5 features: {[s.feature_name for s in scores[:5]]}"
        )
        
        return scores
    
    def select_top_k(
        self,
        scores: List[FeatureScore],
        k: int = 20,
    ) -> List[str]:
        """Select top k features.
        
        Args:
            scores: Feature scores (sorted)
            k: Number of features to select
            
        Returns:
            List of selected feature names
        """
        selected = [s.feature_name for s in scores[:k]]
        self.logger.info(f"Selected top {k} features: {selected}")
        return selected
    
    def select_by_threshold(
        self,
        scores: List[FeatureScore],
        threshold: float = 0.5,
    ) -> List[str]:
        """Select features above threshold.
        
        Args:
            scores: Feature scores
            threshold: Composite score threshold (0-1)
            
        Returns:
            List of selected feature names
        """
        selected = [s.feature_name for s in scores if s.composite_score > threshold]
        self.logger.info(
            f"Selected {len(selected)} features above threshold {threshold}"
        )
        return selected
    
    def _pearson_correlation(self, feature: np.ndarray, target: np.ndarray) -> float:
        """Calculate Pearson correlation.
        
        Args:
            feature: Feature values
            target: Target values
            
        Returns:
            Absolute correlation (0-1)
        """
        try:
            correlation = np.corrcoef(feature, target)[0, 1]
            return abs(correlation) if not np.isnan(correlation) else 0.0
        except Exception:
            return 0.0
    
    def _spearman_rank(self, feature: np.ndarray, target: np.ndarray) -> float:
        """Calculate Spearman rank correlation.
        
        Args:
            feature: Feature values
            target: Target values
            
        Returns:
            Absolute correlation (0-1)
        """
        try:
            # Simple Spearman approximation using rank
            feature_ranks = np.argsort(feature)
            target_ranks = np.argsort(target)
            
            # Correlation of ranks
            correlation = np.corrcoef(feature_ranks, target_ranks)[0, 1]
            return abs(correlation) if not np.isnan(correlation) else 0.0
        except Exception:
            return 0.0
    
    def _kendall_tau(self, feature: np.ndarray, target: np.ndarray) -> float:
        """Calculate Kendall tau correlation.
        
        Args:
            feature: Feature values
            target: Target values
            
        Returns:
            Absolute correlation (0-1)
        """
        try:
            # Count concordant and discordant pairs
            n = len(feature)
            concordant = 0
            discordant = 0
            
            for i in range(n):
                for j in range(i + 1, n):
                    feature_diff = feature[i] - feature[j]
                    target_diff = target[i] - target[j]
                    
                    if (feature_diff > 0 and target_diff > 0) or (feature_diff < 0 and target_diff < 0):
                        concordant += 1
                    elif (feature_diff > 0 and target_diff < 0) or (feature_diff < 0 and target_diff > 0):
                        discordant += 1
            
            if concordant + discordant == 0:
                return 0.0
            
            tau = (concordant - discordant) / (concordant + discordant)
            return abs(tau)
        except Exception:
            return 0.0
    
    def _mutual_information(self, feature: np.ndarray, target: np.ndarray) -> float:
        """Calculate mutual information.
        
        Args:
            feature: Feature values
            target: Target values
            
        Returns:
            Normalized mutual information (0-1)
        """
        try:
            # Bin continuous features
            feature_bins = np.digitize(feature, np.percentile(feature, np.linspace(0, 100, 11)))
            target_bins = target  # Assuming target is discrete
            
            # Joint entropy
            joint_hist = np.histogram2d(feature_bins, target_bins, bins=[10, 3])[0]
            joint_prob = joint_hist / joint_hist.sum()
            
            # Marginal entropies
            feature_prob = joint_prob.sum(axis=1)
            target_prob = joint_prob.sum(axis=0)
            
            # Mutual information
            mi = 0.0
            for i in range(len(feature_prob)):
                for j in range(len(target_prob)):
                    if joint_prob[i, j] > 0:
                        mi += joint_prob[i, j] * np.log(
                            joint_prob[i, j] / (feature_prob[i] * target_prob[j])
                        )
            
            # Normalize by min entropy
            target_entropy = -np.sum(target_prob * np.log(target_prob + 1e-10))
            normalized_mi = mi / (target_entropy + 1e-10)
            
            return max(0.0, min(1.0, normalized_mi))
        except Exception:
            return 0.0
    
    def _feature_stability(
        self,
        feature: np.ndarray,
        lookback_window: int = 252,
    ) -> float:
        """Calculate feature stability (consistency over time).
        
        Args:
            feature: Feature values over time
            lookback_window: Window size for stability check
            
        Returns:
            Stability score (0-1, higher is more stable)
        """
        try:
            if len(feature) < lookback_window * 2:
                return 0.5  # Insufficient data
            
            # Split into two periods
            mid = len(feature) // 2
            first_half = feature[:mid]
            second_half = feature[mid:]
            
            # Compare distributions
            first_mean = np.mean(first_half)
            first_std = np.std(first_half)
            
            second_mean = np.mean(second_half)
            second_std = np.std(second_half)
            
            if first_std == 0 or second_std == 0:
                return 0.5
            
            # Stability: 1 - normalized difference
            mean_diff = abs(first_mean - second_mean) / (abs(first_mean) + 1e-10)
            std_diff = abs(first_std - second_std) / (abs(first_std) + 1e-10)
            
            stability = 1 - np.tanh((mean_diff + std_diff) / 2)
            return max(0.0, min(1.0, stability))
        except Exception:
            return 0.5
    
    def _permutation_importance(
        self,
        model: Any,
        X: np.ndarray,
        y: np.ndarray,
        feature_idx: int,
        n_repeats: int = 10,
    ) -> float:
        """Calculate permutation importance.
        
        Args:
            model: Trained model with predict method
            X: Feature matrix
            y: Target labels
            feature_idx: Feature index
            n_repeats: Number of permutations
            
        Returns:
            Importance score (0-1)
        """
        try:
            # Baseline score
            baseline_pred = model.predict(X)
            baseline_accuracy = np.mean(np.argmax(baseline_pred, axis=1) == y)
            
            # Permuted score
            importances = []
            for _ in range(n_repeats):
                X_permuted = X.copy()
                np.random.shuffle(X_permuted[:, feature_idx])
                
                permuted_pred = model.predict(X_permuted)
                permuted_accuracy = np.mean(np.argmax(permuted_pred, axis=1) == y)
                
                importance = max(0.0, baseline_accuracy - permuted_accuracy)
                importances.append(importance)
            
            return np.mean(importances)
        except Exception:
            return 0.0
    
    def _vif_score(self, X: np.ndarray, feature_idx: int) -> float:
        """Calculate VIF (Variance Inflation Factor).
        
        Args:
            X: Feature matrix
            feature_idx: Feature index
            
        Returns:
            VIF score (1 = no multicollinearity, >5 = problematic)
        """
        try:
            # R-squared of this feature regressed on others
            feature = X[:, feature_idx]
            other_features = np.delete(X, feature_idx, axis=1)
            
            # Simple linear regression approximation
            correlation_matrix = np.corrcoef(X.T)
            r_squared = correlation_matrix[feature_idx, :].sum() ** 2 / len(X)
            
            # VIF = 1 / (1 - R²)
            vif = 1 / (1 - r_squared + 1e-10)
            
            # Normalize to 0-1 (1 means problematic VIF)
            return min(1.0, max(0.0, (vif - 1) / 10))
        except Exception:
            return 0.0
    
    def _determine_category(self, feature_name: str) -> str:
        """Determine feature category from name.
        
        Args:
            feature_name: Feature name
            
        Returns:
            Category string
        """
        name_lower = feature_name.lower()
        
        if any(word in name_lower for word in ['pe', 'pb', 'roe', 'debt', 'dividend']):
            return 'fundamental'
        elif any(word in name_lower for word in ['usd', 'inr', 'rbi', 'rate', 'vix']):
            return 'macro'
        else:
            return 'technical'
    
    def _composite_score(self, score: FeatureScore) -> float:
        """Calculate composite importance score.
        
        Args:
            score: FeatureScore with individual metrics
            
        Returns:
            Composite score (0-1)
        """
        # Weights for each metric
        weights = {
            'correlation': 0.25,  # Average of Pearson, Spearman, Kendall
            'mutual_info': 0.20,
            'stability': 0.15,
            'permutation': 0.20,
            'vif': -0.05,  # Negative: penalize high VIF
            'shap': 0.15,
        }
        
        # Average correlations
        avg_correlation = np.mean([
            score.pearson_correlation,
            score.spearman_rank,
            score.kendall_tau,
        ])
        
        # Composite
        composite = (
            weights['correlation'] * avg_correlation +
            weights['mutual_info'] * score.mutual_information +
            weights['stability'] * score.feature_stability +
            weights['permutation'] * score.permutation_importance +
            weights['vif'] * score.vif_score +
            weights['shap'] * score.shap_importance
        )
        
        return max(0.0, min(1.0, composite))


class RecursiveFeatureElimination:
    """RFE - Recursively eliminate least important features.
    
    Workflow:
    1. Train model on all features
    2. Rank features by importance
    3. Remove least important
    4. Repeat until desired number reached
    5. Return selected features
    """
    
    def __init__(self, n_features_to_select: int = 20):
        """Initialize RFE.
        
        Args:
            n_features_to_select: Number of features to keep
        """
        self.n_features_to_select = n_features_to_select
        self.logger = logger
    
    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        feature_names: List[str],
        model_trainer: Any,
    ) -> List[str]:
        """Fit RFE.
        
        Args:
            X: Feature matrix
            y: Target labels
            feature_names: Feature names
            model_trainer: Callable that trains and returns model
            
        Returns:
            Selected feature names
        """
        self.logger.info(
            f"RFE: Starting with {X.shape[1]} features, "
            f"target {self.n_features_to_select}"
        )
        
        remaining_features = list(range(X.shape[1]))
        remaining_names = feature_names.copy()
        
        while len(remaining_features) > self.n_features_to_select:
            # Train model on remaining features
            X_subset = X[:, remaining_features]
            model = model_trainer(X_subset, y)
            
            # Get importances
            selector = FeatureSelector()
            scores = selector.analyze_features(
                X_subset,
                y,
                remaining_names,
                model=model,
            )
            
            # Remove least important
            worst_feature_idx = len(scores) - 1
            worst_feature = remaining_names[worst_feature_idx]
            
            self.logger.debug(f"Removing: {worst_feature}")
            
            remaining_features.pop(worst_feature_idx)
            remaining_names.pop(worst_feature_idx)
        
        self.logger.info(f"RFE: Selected {len(remaining_names)} features")
        return remaining_names
