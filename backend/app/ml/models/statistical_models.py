"""Statistical forecasting models (ARIMA, SARIMA, GARCH, exponential smoothing)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np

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
        from statsmodels.tsa.arima.model import ARIMA

        cfg = self.config
        if cfg.seasonal:
            raise ValueError("Explicit seasonal order required for SARIMA")
        order = (cfg.p, cfg.d, cfg.q)
        self.result = ARIMA(np.asarray(series, dtype=float), order=order).fit()
        if not self.result.mle_retvals.get("converged"):
            raise ValueError("ARIMA optimisation did not converge")
        self.fitted = True
        return {"model": "ARIMA", "order": order, "fitted": True, "aic": self.result.aic}

    def forecast(self, series=None, steps: int = 1):
        if series is not None:
            self.fit(series)
        if not self.fitted or steps < 1:
            raise ValueError("Fit first and supply a positive horizon")
        result = self.result.get_forecast(steps)
        if series is None:
            return result.predicted_mean
        bounds = result.conf_int()
        return {"forecasts": result.predicted_mean, "lower_bound": bounds[:, 0],
                "upper_bound": bounds[:, 1]}


class GARCHModel:
    """Estimate conditional variance in percent units and return original units."""

    def __init__(self, config: GARCHConfig):
        self.config = config
        self.fitted = False

    def fit(self, returns: np.ndarray) -> dict:
        from arch import arch_model

        data = np.asarray(returns, dtype=float)
        if not np.isfinite(data).all() or data.size < 20 or np.std(data) == 0:
            raise ValueError("Insufficient variation or invalid returns")
        self.result = arch_model(data * 100, p=self.config.p, q=self.config.q,
                                 rescale=False).fit(disp="off")
        if self.result.convergence_flag:
            raise ValueError("GARCH optimisation did not converge")
        self.fitted = True
        return {"model": "GARCH", "fitted": True, "parameters": self.result.params.to_dict()}

    def forecast_variance(self, steps: int = 1) -> np.ndarray:
        if not self.fitted or steps < 1:
            raise ValueError("Fit first and supply a positive horizon")
        return self.result.forecast(horizon=steps).variance.values[-1] / 10000

    def forecast_volatility(self, returns: np.ndarray, steps: int = 1) -> dict:
        self.fit(returns)
        vol = np.sqrt(self.forecast_variance(steps))
        return {"volatility_forecast": vol, "mean_volatility": float(vol.mean())}


@dataclass
class ESConfig:
    alpha: float = 0.3
    gamma: float = 0.1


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
        self.vector_output = isinstance(alpha, ESConfig)
        if self.vector_output:
            alpha, beta = alpha.alpha, alpha.gamma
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
        if self.vector_output:
            return forecast_array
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

