"""End-to-end ML pipeline integration.

Coordinates all ML components:
1. Feature engineering
2. Model selection & ensemble
3. Prediction generation
4. Outcome tracking
5. Retraining & drift detection

Implements the full forecast generation workflow with error handling and logging.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class PredictionRequest:
    """Request for price forecast."""
    
    instrument_id: int
    symbol: str
    looback_days: int = 365
    forecast_horizon: str = '1d'  # '1d', '5d', '1m'
    include_confidence: bool = True
    include_explanation: bool = True


@dataclass
class PredictionResponse:
    """Response with forecast and metadata."""
    
    prediction_id: str
    instrument_id: int
    symbol: str
    forecast_timestamp: datetime
    
    signal: str  # 'bullish_research_signal', 'bearish_research_signal', 'neutral'
    
    prob_up: float  # P(close > current)
    prob_neutral: float
    prob_down: float  # P(close < current)
    
    price_target_low: float
    price_target_high: float
    
    confidence_score: float  # 0-100
    model_agreement: float  # % of models agreeing
    
    supporting_factors: List[Dict[str, Any]]
    opposing_factors: List[Dict[str, Any]]
    
    historical_accuracy: float  # % correct on similar setups
    similar_cases: List[Dict[str, Any]]
    
    expiry_at: datetime
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


class ForecastPipeline:
    """End-to-end ML pipeline for generating forecasts.
    
    Workflow:
    1. Load historical price & feature data
    2. Build feature vectors
    3. Run ensemble of models
    4. Calibrate probabilities
    5. Generate explanation
    6. Record prediction for tracking
    
    Example:
        >>> pipeline = ForecastPipeline(config)
        >>> request = PredictionRequest(instrument_id=1, symbol='INFY')
        >>> response = await pipeline.generate_forecast(request)
    """
    
    def __init__(
        self,
        config: Dict[str, Any],
        ensemble: Optional[Any] = None,
        calibrator: Optional[Any] = None,
        feedback_loop: Optional[Any] = None,
    ):
        """Initialize pipeline.
        
        Args:
            config: Pipeline configuration
            ensemble: Ensemble model (optional)
            calibrator: Probability calibrator (optional)
            feedback_loop: Feedback tracking system (optional)
        """
        self.config = config
        self.ensemble = ensemble
        self.calibrator = calibrator
        self.feedback_loop = feedback_loop
        
        self.logger = logger
    
    async def generate_forecast(
        self,
        request: PredictionRequest,
        prices: pd.DataFrame,
        features: Optional[pd.DataFrame] = None,
    ) -> PredictionResponse:
        """Generate price forecast.
        
        Args:
            request: Forecast request
            prices: Historical price data with OHLCV
            features: Pre-computed features (optional)
            
        Returns:
            PredictionResponse with forecast and metadata
            
        Raises:
            ValueError: If input data invalid
        """
        self.logger.info(f"Generating forecast for {request.symbol}")
        
        # 1. Validate input
        if len(prices) < 20:
            raise ValueError(f"Insufficient price data: {len(prices)} < 20")
        
        # 2. Build features
        if features is None:
            # Import and build
            from app.ml.features.advanced_indicators import AdvancedIndicatorBuilder
            builder = AdvancedIndicatorBuilder()
            features = builder.build_all(prices)
        
        # 3. Prepare input for model
        # Take last row as current prediction point
        X = features.iloc[-1:].values  # shape (1, n_features)
        
        # 4. Generate predictions from ensemble
        if self.ensemble is None:
            # Empirical baseline using only realised horizon returns.
            horizon = self._parse_horizon(request.forecast_horizon)
            realized = prices["close"].pct_change(horizon).dropna().to_numpy()
            if horizon < 1 or len(realized) < 10:
                raise ValueError("Insufficient realised returns")
            predictions = np.array([[(realized < -0.001).mean(),
                                     (np.abs(realized) <= 0.001).mean(),
                                     (realized > 0.001).mean()]])
        else:
            predictions = self.ensemble.predict(X)  # shape (1, 3)
        
        # 5. Calibrate probabilities
        if self.calibrator is not None:
            predictions = self.calibrator.calibrate(predictions)
        
        # 6. Extract prediction
        probs = predictions[0]  # shape (3,)
        prob_down, prob_neutral, prob_up = probs
        
        # 7. Generate signal
        signal = self._generate_signal(prob_down, prob_neutral, prob_up)
        
        # 8. Calculate price targets
        current_price = prices.iloc[-1]['close']
        price_target_low, price_target_high = self._estimate_price_targets(
            current_price,
            prob_up,
            prob_down,
        )
        
        # 9. Generate explanation
        factors = self._extract_factors(features.iloc[-1], prices)
        
        # 10. Calculate confidence
        confidence = max(prob_up, prob_down, prob_neutral) * 100
        
        # 11. Build response
        prediction_id = self._generate_prediction_id()
        horizon_days = self._parse_horizon(request.forecast_horizon)
        
        response = PredictionResponse(
            prediction_id=prediction_id,
            instrument_id=request.instrument_id,
            symbol=request.symbol,
            forecast_timestamp=datetime.utcnow(),
            signal=signal,
            prob_up=float(prob_up),
            prob_neutral=float(prob_neutral),
            prob_down=float(prob_down),
            price_target_low=float(price_target_low),
            price_target_high=float(price_target_high),
            confidence_score=float(confidence),
            model_agreement=0.85,  # Mock
            supporting_factors=factors['supporting'],
            opposing_factors=factors['opposing'],
            historical_accuracy=0.62,  # Mock
            similar_cases=[],  # Mock
            expiry_at=datetime.utcnow() + timedelta(days=horizon_days),
        )
        
        # 12. Record prediction
        if self.feedback_loop is not None:
            self.feedback_loop.record_prediction(response)
        
        self.logger.info(
            f"Forecast generated: {request.symbol} signal={signal} "
            f"prob_up={prob_up:.2%} confidence={confidence:.0f}%"
        )
        
        return response
    
    def _generate_signal(
        self,
        prob_down: float,
        prob_neutral: float,
        prob_up: float,
    ) -> str:
        """Generate signal from probabilities.
        
        Args:
            prob_down: Probability of price decrease
            prob_neutral: Probability of no significant move
            prob_up: Probability of price increase
            
        Returns:
            Signal string
        """
        max_prob = max(prob_down, prob_neutral, prob_up)
        
        if max_prob < 0.35:
            return 'neutral'
        
        if prob_up > prob_down and prob_up > 0.4:
            return 'bullish_research_signal'
        elif prob_down > prob_up and prob_down > 0.4:
            return 'bearish_research_signal'
        else:
            return 'neutral'
    
    def _estimate_price_targets(
        self,
        current_price: float,
        prob_up: float,
        prob_down: float,
    ) -> Tuple[float, float]:
        """Estimate price target range.
        
        Args:
            current_price: Current price
            prob_up: Probability of up move
            prob_down: Probability of down move
            
        Returns:
            (target_low, target_high) tuple
        """
        # Simple estimation: use volatility * probability
        # In production, would use more sophisticated methods
        
        atr_pct = 0.02  # 2% average true range
        
        if prob_up > prob_down:
            # Bullish scenario
            target_high = current_price * (1 + atr_pct * 2)
            target_low = current_price * (1 - atr_pct)
        else:
            # Bearish scenario
            target_high = current_price * (1 + atr_pct)
            target_low = current_price * (1 - atr_pct * 2)
        
        return target_low, target_high
    
    def _extract_factors(
        self,
        features_row: pd.Series,
        prices: pd.DataFrame,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Extract supporting and opposing factors.
        
        Args:
            features_row: Latest feature values
            prices: Price data
            
        Returns:
            Dict with 'supporting' and 'opposing' lists
        """
        supporting = []
        opposing = []
        
        # Extract key indicators
        if 'rsi_14' in features_row:
            rsi = features_row['rsi_14']
            if rsi > 70:
                opposing.append({
                    'feature': 'RSI > 70 (overbought)',
                    'value': f"{rsi:.0f}",
                    'contribution': -0.1,
                })
            elif rsi < 30:
                supporting.append({
                    'feature': 'RSI < 30 (oversold)',
                    'value': f"{rsi:.0f}",
                    'contribution': +0.1,
                })
        
        if 'macd_signal' in features_row and 'macd' in features_row:
            if features_row['macd'] > features_row['macd_signal']:
                supporting.append({
                    'feature': 'MACD > Signal (bullish)',
                    'value': f"{features_row['macd']:.2f}",
                    'contribution': +0.08,
                })
            else:
                opposing.append({
                    'feature': 'MACD < Signal (bearish)',
                    'value': f"{features_row['macd']:.2f}",
                    'contribution': -0.08,
                })
        
        return {
            'supporting': supporting[:3],  # Top 3
            'opposing': opposing[:3],
        }
    
    def _generate_prediction_id(self) -> str:
        """Generate unique prediction ID."""
        import uuid
        return str(uuid.uuid4())[:12]
    
    def _parse_horizon(self, horizon: str) -> int:
        """Parse horizon string to days.
        
        Args:
            horizon: Horizon string like '1d', '5d', '1m'
            
        Returns:
            Number of days
        """
        if horizon.endswith('d'):
            return int(horizon[:-1])
        elif horizon.endswith('m'):
            return int(horizon[:-1]) * 30
        else:
            return 1


class PipelineConfig:
    """Configuration for ML pipeline."""
    
    # Model selection
    MODEL_ENSEMBLE_METHOD = 'weighted_average'
    MODEL_MIN_ENSEMBLE_SIZE = 2
    MODEL_TIMEOUT_SECONDS = 5
    
    # Feature engineering
    FEATURE_LOOKBACK_DAYS = 365
    FEATURE_CACHE_TTL_HOURS = 1
    FEATURE_MISSING_VALUE_STRATEGY = 'forward_fill'
    
    # Probability calibration
    CALIBRATION_METHOD = 'temperature'  # 'temperature', 'platt', 'isotonic'
    CALIBRATION_PATIENCE = 10
    
    # Drift detection
    DRIFT_DETECTION_ENABLED = True
    DRIFT_CHECK_FREQUENCY_HOURS = 24
    DRIFT_THRESHOLD_KS_STAT = 0.1
    
    # Retraining
    RETRAINING_MIN_DRIFT = 0.05
    RETRAINING_MIN_ACCURACY_DROP = 0.05
    RETRAINING_FREQUENCY_DAYS = 7
    
    # Logging
    LOG_LEVEL = 'INFO'
    LOG_PREDICTIONS = True
    LOG_PERFORMANCE_METRICS = True


async def test_pipeline():
    """Quick pipeline test."""
    logger.info("Testing ML pipeline...")
    
    # Create dummy data
    dates = pd.date_range('2023-01-01', periods=100)
    prices = pd.DataFrame({
        'open': np.random.randn(100).cumsum() + 100,
        'high': np.random.randn(100).cumsum() + 101,
        'low': np.random.randn(100).cumsum() + 99,
        'close': np.random.randn(100).cumsum() + 100,
        'volume': np.random.randint(1000, 10000, 100),
    }, index=dates)
    
    # Initialize pipeline
    pipeline = ForecastPipeline(config={})
    
    # Generate forecast
    request = PredictionRequest(
        instrument_id=1,
        symbol='INFY',
        looback_days=100,
        forecast_horizon='1d',
    )
    
    try:
        response = await pipeline.generate_forecast(request, prices)
        logger.info(f"Forecast: {response.symbol} -> {response.signal}")
    except Exception as e:
        logger.error(f"Pipeline test failed: {e}")


if __name__ == '__main__':
    import asyncio
    asyncio.run(test_pipeline())
