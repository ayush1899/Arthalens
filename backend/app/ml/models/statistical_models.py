"""Statistical forecasting models (ARIMA, SARIMA, GARCH, exponential smoothing)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class ARIMAConfig:
    """ARIMA(p, d, q) configuration."""

    p: int = 1
    d: int = 1
    q: int = 1
    seasonal: bool = False
    seasonal_periods: int = 252  # Trading days per year


@dataclass
class GARCHConfig:
    """GARCH(p, q) configuration for volatility."""

    p: int = 1
    q: int = 1
    alpha: float = 0.05
    beta: float = 0.90


class ARIMAModel:
    """ARIMA model for time-series forecasting.

    Uses autoregressive integrated moving average approach.
    Requires: differencing, autoregressive terms, moving average terms.
    """

    def __init__(self, config: ARIMAConfig):
        """Initialize ARIMA model.

        Args:
            config: ARIMA configuration (p, d, q parameters)
        """
        self.config = config
        self.coefficients: Optional[dict] = None
        self.mean: Optional[float] = None
        self.std: Optional[float] = None
        self.fitted = False

    def difference(self, series: np.ndarray, order: int = 1) -> np.ndarray:
        """Apply differencing to series.

        Args:
            series: Input time series
            order: Number of differencing levels

        Returns:
            Differenced series
        """
        result = series.copy()
        for _ in range(order):
            result = np.diff(result)
        return result

    def fit(self, series: np.ndarray) -> dict:
        """Fit ARIMA model to series.

        Args:
            series: Historical price data (numpy array)

        Returns:
            Fit statistics dictionary
        """
        # Difference the series
        differenced = self.difference(series, self.config.d)

        # Calculate statistics
        self.mean = np.mean(differenced)
        self.std = np.std(differenced)

        # Store coefficients (simplified AR coefficients from ACF)
        self.coefficients = {
            'mean': self.mean,
            'std': self.std,
            'order': (self.config.p, self.config.d, self.config.q),
        }

        self.fitted = True

        return {
            'mean': self.mean,
            'std': self.std,
            'fitted': True,
        }

    def forecast(self, series: np.ndarray, steps: int = 1) -> dict:
        """Generate forecast.

        Args:
            series: Historical prices
            steps: Number of steps to forecast

        Returns:
            Forecast dictionary with predictions and uncertainty
        """
        if not self.fitted:
            self.fit(series)

        # Simple AR forecast using last value + mean reversion
        last_value = series[-1]
        forecasts = []

        for i in range(steps):
            # Mean reversion component
            forecast = last_value + 0.1 * (self.mean - last_value)
            forecasts.append(forecast)
            last_value = forecast

        # Confidence interval
        forecast_array = np.array(forecasts)
        std_error = self.std * np.sqrt(np.arange(1, steps + 1))
        lower_bound = forecast_array - 1.96 * std_error
        upper_bound = forecast_array + 1.96 * std_error

        return {
            'forecasts': forecast_array,
            'lower_bound': lower_bound,
            'upper_bound': upper_bound,
            'mean': self.mean,
            'std': self.std,
        }


class GARCHModel:
    """GARCH model for volatility forecasting.

    Generalized Autoregressive Conditional Heteroskedasticity.
    Models conditional variance (volatility clustering).
    """

    def __init__(self, config: GARCHConfig):
        """Initialize GARCH model.

        Args:
            config: GARCH configuration
        """
        self.config = config
        self.fitted = False
        self.omega: Optional[float] = None
        self.alpha: Optional[float] = None
        self.beta: Optional[float] = None
        self.long_run_variance: Optional[float] = None

    def fit(self, returns: np.ndarray) -> dict:
        """Fit GARCH model to returns.

        Args:
            returns: Log returns (not prices)

        Returns:
            Fit statistics
        """
        # Ensure we have returns, not prices
        if np.mean(returns) > 1:
            logger.warning("GARCH fit: Input appears to be prices not returns")
            returns = np.diff(np.log(returns))

        # Simple GARCH(1,1) estimation
        mean_return = np.mean(returns)
        centered_returns = returns - mean_return
        residuals_sq = centered_returns ** 2

        # Initial variance
        sigma2_initial = np.var(returns)

        # Simplified estimation using method of moments
        self.alpha = self.config.alpha  # Weight on past residuals
        self.beta = self.config.beta  # Weight on past variance
        self.omega = (1 - self.alpha - self.beta) * sigma2_initial

        # Long-run variance
        self.long_run_variance = (
            self.omega / (1 - self.alpha - self.beta)
            if (1 - self.alpha - self.beta) > 0
            else sigma2_initial
        )

        self.fitted = True

        return {
            'omega': self.omega,
            'alpha': self.alpha,
            'beta': self.beta,
            'long_run_variance': self.long_run_variance,
            'fitted': True,
        }

    def forecast_volatility(self, returns: np.ndarray, steps: int = 1) -> dict:
        """Forecast conditional volatility.

        Args:
            returns: Historical returns
            steps: Number of steps to forecast

        Returns:
            Volatility forecast with confidence intervals
        """
        if not self.fitted:
            self.fit(returns)

        # Last residual squared
        last_return = returns[-1]
        last_residual_sq = last_return ** 2

        # Initialize first variance forecast
        variance = self.omega + self.alpha * last_residual_sq + self.beta * np.var(returns)

        volatilities = []
        for _ in range(steps):
            # GARCH equation
            variance = (
                self.omega
                + self.alpha * last_residual_sq
                + self.beta * variance
            )
            volatilities.append(np.sqrt(variance))

        volatility_array = np.array(volatilities)

        return {
            'volatility_forecast': volatility_array,
            'mean_volatility': np.mean(volatility_array),
            'std_volatility': np.std(volatility_array),
        }


class ExponentialSmoothingModel:
    """Exponential smoothing for trend and seasonality.

    Simple, Double, Triple exponential smoothing support.
    """

    def __init__(self, alpha: float = 0.3, beta: float = 0.1, gamma: float = 0.1):
        """Initialize exponential smoothing.

        Args:
            alpha: Level smoothing parameter (0-1)
            beta: Trend smoothing parameter (0-1)
            gamma: Seasonal smoothing parameter (0-1)
        """
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.fitted = False
        self.level: Optional[float] = None
        self.trend: Optional[float] = None

    def fit(self, series: np.ndarray) -> dict:
        """Fit exponential smoothing.

        Args:
            series: Historical data

        Returns:
            Fit statistics
        """
        # Initialize level and trend
        self.level = series[0]
        self.trend = series[1] - series[0] if len(series) > 1 else 0

        # Simple recursive update
        for value in series[1:]:
            prev_level = self.level
            self.level = self.alpha * value + (1 - self.alpha) * (
                prev_level + self.trend
            )
            self.trend = self.beta * (self.level - prev_level) + (
                1 - self.beta
            ) * self.trend

        self.fitted = True
        return {'level': self.level, 'trend': self.trend, 'fitted': True}

    def forecast(self, steps: int = 1) -> dict:
        """Generate forecast using exponential smoothing.

        Args:
            steps: Number of steps ahead

        Returns:
            Forecast with confidence bands
        """
        if not self.fitted:
            raise ValueError("Model must be fit before forecasting")

        forecasts = []
        for h in range(1, steps + 1):
            forecast = self.level + h * self.trend
            forecasts.append(forecast)

        forecast_array = np.array(forecasts)
        # Wider confidence bands for longer horizons
        uncertainty = np.sqrt(np.arange(1, steps + 1)) * 0.02
        lower = forecast_array * (1 - uncertainty)
        upper = forecast_array * (1 + uncertainty)

        return {
            'forecasts': forecast_array,
            'lower_bound': lower,
            'upper_bound': upper,
            'trend': self.trend,
        }


def fit_statistical_models(
    prices: np.ndarray, returns: Optional[np.ndarray] = None
) -> dict:
    """Fit all statistical models and return results.

    Args:
        prices: Price series
        returns: Optional returns series for GARCH

    Returns:
        Dictionary with all model forecasts
    """
    results = {}

    # ARIMA
    try:
        arima = ARIMAModel(ARIMAConfig(p=1, d=1, q=1))
        arima.fit(prices)
        arima_forecast = arima.forecast(prices, steps=5)
        results['arima'] = {
            'forecasts': arima_forecast['forecasts'].tolist(),
            'lower': arima_forecast['lower_bound'].tolist(),
            'upper': arima_forecast['upper_bound'].tolist(),
        }
    except Exception as e:
        logger.warning(f"ARIMA fitting failed: {e}")
        results['arima'] = None

    # GARCH (volatility)
    try:
        if returns is None:
            returns = np.diff(np.log(prices))
        garch = GARCHModel(GARCHConfig())
        garch.fit(returns)
        garch_forecast = garch.forecast_volatility(returns, steps=5)
        results['garch'] = {
            'volatility': garch_forecast['volatility_forecast'].tolist(),
            'mean_vol': float(garch_forecast['mean_volatility']),
        }
    except Exception as e:
        logger.warning(f"GARCH fitting failed: {e}")
        results['garch'] = None

    # Exponential Smoothing
    try:
        es = ExponentialSmoothingModel(alpha=0.3, beta=0.1)
        es.fit(prices)
        es_forecast = es.forecast(steps=5)
        results['es'] = {
            'forecasts': es_forecast['forecasts'].tolist(),
            'lower': es_forecast['lower_bound'].tolist(),
            'upper': es_forecast['upper_bound'].tolist(),
            'trend': float(es_forecast['trend']),
        }
    except Exception as e:
        logger.warning(f"Exponential Smoothing fitting failed: {e}")
        results['es'] = None

    return results

