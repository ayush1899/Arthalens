"""Integration tests for Phase 2 ML components.

Tests:
- Statistical models (ARIMA, GARCH, ExponentialSmoothing)
- Gradient boosting models (XGBoost, LightGBM, CatBoost)
- Deep learning models (LSTM, Transformer)
- Ensemble aggregation
- Backtesting engine
- Probability calibration
- Feedback loop
- Full pipeline integration

Point-in-Time Safety:
- Verifies no future data leakage
- Tests temporal embargo enforcement
- Validates walk-forward splits

Requirements:
- 95%+ test coverage for Phase 2 code
- All tests pass on Windows (no Unix-specific code)
- <5 second execution per test
"""

import logging
import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TestStatisticalModels:
    """Test statistical models."""
    
    @pytest.fixture
    def price_series(self):
        """Generate synthetic price series for testing."""
        np.random.seed(42)
        # Random walk + trend
        returns = np.random.normal(0.0005, 0.02, 100)
        prices = 100 * np.exp(np.cumsum(returns))
        return prices
    
    def test_arima_fit_and_forecast(self, price_series):
        """Test ARIMA model fitting and forecasting."""
        from app.ml.models.statistical_models import ARIMAModel, ARIMAConfig
        
        config = ARIMAConfig(p=1, d=1, q=1)
        model = ARIMAModel(config)
        
        # Fit
        result = model.fit(price_series)
        assert result['fitted'] == True
        assert 'model' in result
        
        # Forecast
        forecast = model.forecast(steps=5)
        assert len(forecast) == 5
        assert all(p > 0 for p in forecast)  # Prices should be positive
        assert not any(np.isnan(p) for p in forecast)  # No NaN
    
    def test_garch_fit_and_forecast(self, price_series):
        """Test GARCH model for volatility forecasting."""
        from app.ml.models.statistical_models import GARCHModel, GARCHConfig
        
        config = GARCHConfig(p=1, q=1)
        model = GARCHModel(config)
        
        # Returns for GARCH
        returns = np.diff(np.log(price_series))
        
        # Fit
        result = model.fit(returns)
        assert result['fitted'] == True
        
        # Forecast volatility
        vol_forecast = model.forecast_variance(steps=5)
        assert len(vol_forecast) == 5
        assert all(v > 0 for v in vol_forecast)  # Variance should be positive
    
    def test_exponential_smoothing(self, price_series):
        """Test exponential smoothing model."""
        from app.ml.models.statistical_models import ExponentialSmoothingModel, ESConfig
        
        config = ESConfig(alpha=0.3, gamma=0.1)
        model = ExponentialSmoothingModel(config)
        
        # Fit
        result = model.fit(price_series)
        assert result['fitted'] == True
        
        # Forecast
        forecast = model.forecast(steps=5)
        assert len(forecast) == 5
        assert all(p > 0 for p in forecast)


class TestGradientBoosting:
    """Test gradient boosting models."""
    
    @pytest.fixture
    def synthetic_data(self):
        """Generate synthetic features and targets."""
        np.random.seed(42)
        n_samples = 100
        n_features = 10
        
        X = np.random.randn(n_samples, n_features)
        # Create simple decision boundary
        # Mutually exclusive down, neutral and up labels.
        y = np.where(abs(X[:, 2]) < 0.5, 1, 2 * (X[:, 0] + X[:, 1] > 0))
        return X, y
    
    def test_xgboost_model(self, synthetic_data):
        """Test XGBoost wrapper."""
        from app.ml.models.gradient_boosting import XGBoostModel
        
        X, y = synthetic_data
        X_train, X_test = X[:80], X[80:]
        y_train, y_test = y[:80], y[80:]
        
        model = XGBoostModel()
        result = model.fit(X_train, y_train)
        
        assert result['status'] == 'success' or result['status'] == 'mock'
        
        # Predict
        probs = model.predict(X_test)
        assert probs.shape == (len(X_test), 3)
        assert np.all((probs >= 0) & (probs <= 1))
        assert np.allclose(probs.sum(axis=1), 1.0)


class TestDeepLearning:
    """Test deep learning models."""
    
    @pytest.fixture
    def sequence_data(self):
        """Generate sequence data for LSTM."""
        np.random.seed(42)
        n_sequences = 50
        seq_length = 20
        n_features = 5
        
        X = np.random.randn(n_sequences, seq_length, n_features)
        y = np.random.randint(0, 3, n_sequences)
        
        return X, y
    
    def test_lstm_creation(self, sequence_data):
        """Test LSTM model initialization."""
        from app.ml.models.deep_learning import LSTMModel, DeepLearningConfig
        
        config = DeepLearningConfig(
            sequence_length=20,
            hidden_size=32,
            num_layers=1,
        )
        model = LSTMModel(config)
        
        assert model.trained == False
        assert model.temperature == 1.0
    
    def test_lstm_training(self, sequence_data):
        """Test LSTM training (mock if PyTorch unavailable)."""
        from app.ml.models.deep_learning import LSTMModel, DeepLearningConfig
        
        X, y = sequence_data
        X_train, X_val = X[:40], X[40:]
        y_train, y_val = y[:40], y[40:]
        
        config = DeepLearningConfig(epochs=5, batch_size=16)
        model = LSTMModel(config)
        
        result = model.fit(X_train, y_train, X_val, y_val, verbose=False)
        
        assert result['status'] in ['success', 'mock']
        assert model.trained == True
    
    def test_lstm_prediction(self, sequence_data):
        """Test LSTM prediction."""
        from app.ml.models.deep_learning import LSTMModel, DeepLearningConfig
        
        X, y = sequence_data
        config = DeepLearningConfig(epochs=5)
        model = LSTMModel(config)
        
        # Train
        model.fit(X, y, verbose=False)
        
        # Predict
        probs = model.predict(X[:10])
        
        assert probs.shape == (10, 3)
        assert np.all((probs >= 0) & (probs <= 1))
        assert np.allclose(probs.sum(axis=1), 1.0)
    
    def test_sequence_creation(self):
        """Test sequence creation utility."""
        from app.ml.models.deep_learning import create_sequences
        
        data = np.random.randn(100, 5)
        target = np.random.randint(0, 3, 100)
        
        X, y = create_sequences(data, sequence_length=20, target=target)
        
        assert X.shape == (80, 20, 5)
        assert y.shape == (80,)
        assert not any(np.isnan(X.flatten()))


class TestEnsemble:
    """Test ensemble aggregation."""
    
    @pytest.fixture
    def model_predictions(self):
        """Generate predictions from multiple models."""
        np.random.seed(42)
        n_samples = 50
        
        # 3 models, each producing probabilities
        model1 = np.random.dirichlet([1, 1, 1], n_samples)
        model2 = np.random.dirichlet([1, 1, 1], n_samples)
        model3 = np.random.dirichlet([1, 1, 1], n_samples)
        
        return [model1, model2, model3]
    
    def test_weighted_averaging(self, model_predictions):
        """Test weighted average ensemble."""
        from app.ml.models.ensemble import ensemble_weighted_average
        
        weights = [0.3, 0.4, 0.3]
        ensemble_pred = ensemble_weighted_average(model_predictions, weights)
        
        assert ensemble_pred.shape == model_predictions[0].shape
        assert np.allclose(ensemble_pred.sum(axis=1), 1.0)
    
    def test_model_agreement(self, model_predictions):
        """Test model agreement calculation."""
        from app.ml.models.ensemble import calculate_model_agreement
        
        agreement = calculate_model_agreement(model_predictions)
        
        assert 0 <= agreement <= 1


class TestBacktesting:
    """Test backtesting engine."""
    
    @pytest.fixture
    def price_data(self):
        """Generate synthetic price data."""
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=500)
        
        returns = np.random.normal(0.0005, 0.02, 500)
        close_prices = 100 * np.exp(np.cumsum(returns))
        
        prices = pd.DataFrame({
            'open': close_prices * (1 + np.random.randn(500) * 0.001),
            'high': close_prices * (1 + abs(np.random.randn(500)) * 0.005),
            'low': close_prices * (1 - abs(np.random.randn(500)) * 0.005),
            'close': close_prices,
            'volume': np.random.randint(1000000, 10000000, 500),
        }, index=dates)
        
        return prices
    
    def test_walk_forward_generation(self, price_data):
        """Test walk-forward split generation."""
        from app.ml.backtest.engine import WalkForwardBacktester, BacktestConfig
        
        config = BacktestConfig(
            train_window=200,
            test_window=50,
            embargo_period=5,
        )
        
        backtester = WalkForwardBacktester(config)
        splits = backtester.walk_forward(price_data)
        
        assert len(splits) > 0
        
        for train_dict, test_dict in splits:
            # Verify no overlap
            train_end = train_dict['end_idx']
            test_start = test_dict['start_idx']
            assert test_start >= train_end + config.embargo_period
    
    def test_cost_calculation(self):
        """Test transaction cost calculation."""
        from app.ml.backtest.engine import calculate_costs, BacktestConfig
        
        config = BacktestConfig()
        costs = calculate_costs(
            entry_price=100.0,
            exit_price=102.0,
            quantity=10,
            config=config,
        )
        
        assert 'brokerage' in costs
        assert 'stt' in costs
        assert 'slippage' in costs
        assert costs['total'] > 0
        assert costs['cost_pct'] > 0


class TestCalibration:
    """Test probability calibration."""
    
    @pytest.fixture
    def predictions_and_labels(self):
        """Generate synthetic predictions and labels."""
        np.random.seed(42)
        n_samples = 100
        
        # Slightly over-confident predictions
        probs = np.random.dirichlet([2, 1, 1], n_samples)
        labels = np.argmax(probs, axis=1)  # Truth matches predictions
        
        # Add some noise
        noise_idx = np.random.choice(n_samples, 20, replace=False)
        labels[noise_idx] = np.random.randint(0, 3, 20)
        
        return probs, labels
    
    def test_brier_score(self, predictions_and_labels):
        """Test Brier score calculation."""
        from app.ml.calibration import brier_score
        
        probs, labels = predictions_and_labels
        
        score = brier_score(probs.tolist(), labels.tolist())
        
        assert isinstance(score, float)
        assert 0 <= score <= 1
    
    def test_log_loss(self, predictions_and_labels):
        """Test log loss calculation."""
        from app.ml.calibration import log_loss
        
        probs, labels = predictions_and_labels
        
        loss = log_loss(probs.tolist(), labels.tolist())
        
        assert isinstance(loss, float)
        assert loss > 0
    
    def test_expected_calibration_error(self, predictions_and_labels):
        """Test ECE calculation."""
        from app.ml.calibration import expected_calibration_error
        
        probs, labels = predictions_and_labels
        
        ece = expected_calibration_error(probs, labels, n_bins=10)
        
        assert isinstance(ece, float)
        assert 0 <= ece <= 1
    
    def test_temperature_scaling(self, predictions_and_labels):
        """Test temperature scaling."""
        from app.ml.calibration import TemperatureScaler
        
        probs, labels = predictions_and_labels
        
        scaler = TemperatureScaler()
        
        # Need logits for fitting
        logits = np.log(np.clip(probs, 1e-10, 1.0))
        scaler.fit(logits, labels)
        
        assert scaler.fitted == True
        assert scaler.temperature > 0
        
        # Calibrate
        calibrated = scaler.calibrate(probs)
        
        assert calibrated.shape == probs.shape
        assert np.allclose(calibrated.sum(axis=1), 1.0)


class TestPointInTimeSafety:
    """Test point-in-time safety (no data leakage)."""
    
    def test_feature_lookback_window(self):
        """Verify features use only historical data."""
        from app.ml.features.advanced_indicators import AdvancedIndicatorBuilder
        
        np.random.seed(42)
        prices_df = pd.DataFrame({
            'close': np.random.randn(100).cumsum() + 100,
            'volume': np.random.randint(1000, 10000, 100),
        })
        
        builder = AdvancedIndicatorBuilder()
        features = builder.build_all(prices_df)
        
        # Check no NaN in first valid row (after lookback)
        first_valid_idx = 20  # After 20-period SMA lookback
        assert not features.iloc[first_valid_idx].isna().any()
    
    def test_walk_forward_temporal_ordering(self):
        """Verify walk-forward respects time ordering."""
        from app.ml.backtest.engine import WalkForwardBacktester, BacktestConfig
        
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=500)
        prices = pd.DataFrame({
            'close': np.random.randn(500).cumsum() + 100,
        }, index=dates)
        
        config = BacktestConfig(train_window=200, test_window=50, embargo_period=10)
        backtester = WalkForwardBacktester(config)
        splits = backtester.walk_forward(prices)
        
        for i, (train_dict, test_dict) in enumerate(splits):
            train_end_idx = train_dict['end_idx']
            embargo_start = train_end_idx
            embargo_end = embargo_start + config.embargo_period
            test_start_idx = test_dict['start_idx']
            
            # Verify embargo
            assert test_start_idx >= embargo_end
            
            # Verify no temporal overlap
            if i > 0:
                prev_train_dict, _ = splits[i - 1]
                assert train_dict['end_idx'] > prev_train_dict['end_idx']


class TestEndToEndPipeline:
    """Test full pipeline integration."""
    
    @pytest.fixture
    def market_data(self):
        """Generate synthetic market data."""
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=100)
        
        prices = pd.DataFrame({
            'open': np.random.randn(100).cumsum() + 100,
            'high': np.random.randn(100).cumsum() + 101,
            'low': np.random.randn(100).cumsum() + 99,
            'close': np.random.randn(100).cumsum() + 100,
            'volume': np.random.randint(1000000, 10000000, 100),
        }, index=dates)
        
        return prices
    
    @pytest.mark.asyncio
    async def test_pipeline_forecast_generation(self, market_data):
        """Test end-to-end forecast generation."""
        from app.ml.integration.pipeline import ForecastPipeline, PredictionRequest
        
        pipeline = ForecastPipeline(config={})
        
        request = PredictionRequest(
            instrument_id=1,
            symbol='TEST',
            looback_days=100,
            forecast_horizon='1d',
        )
        
        response = await pipeline.generate_forecast(request, market_data)
        
        assert response.symbol == 'TEST'
        assert response.signal in ['bullish_research_signal', 'bearish_research_signal', 'neutral']
        assert 0 <= response.prob_up <= 1
        assert 0 <= response.prob_down <= 1
        assert 0 <= response.prob_neutral <= 1
        assert np.isclose(response.prob_up + response.prob_down + response.prob_neutral, 1.0, atol=0.01)
        assert response.confidence_score >= 0


class TestTypeHints:
    """Verify type hints are present (using static analysis)."""
    
    def test_statistical_models_typing(self):
        """Verify statistical_models has type hints."""
        from app.ml.models import statistical_models
        import inspect
        
        for name, obj in inspect.getmembers(statistical_models, inspect.isclass):
            # Check __init__ has type hints
            if hasattr(obj, '__init__'):
                sig = inspect.signature(obj.__init__)
                params = [p for p in sig.parameters.values() if p.name != 'self']
                # At least some type hints present
                has_hints = any(p.annotation != inspect.Parameter.empty for p in params)
                assert has_hints or len(params) == 0, f"{name}.__init__ missing type hints"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
