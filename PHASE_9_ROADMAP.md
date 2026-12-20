# Phase 9: Production Deployment - Complete Roadmap

## Overview

**Phase 9** is the final phase of ArthaLens. It delivers a production-ready system with REST APIs, real-time WebSocket streams, automated scheduling, and comprehensive monitoring.

**Status:** Ready to implement  
**Estimated LOC:** 1,500+  
**Estimated Tests:** 15+  
**Estimated Duration:** 2-3 hours direct implementation  

---

## Project Status Summary

| Phase | Component | Status | LOC |
|-------|-----------|--------|-----|
| 1 | Foundation | ✅ | Spec |
| 2 | Advanced ML | ✅ | 5,100 |
| 3 | Self-Learning | ✅ | 2,900 |
| 4 | Features | ✅ | 1,500 |
| 5 | News & Sentiment | ✅ | 2,200 |
| 6 | Trading Signals | ✅ | 2,745 |
| 7 | Portfolio Management | ✅ | 2,486 |
| 8 | Risk Management | ✅ | 1,635 |
| **9** | **Production Deployment** | **⏳** | **1,500+** |
| | **TOTAL** | **~88%** | **19,400+** |

---

## Phase 9 Architecture

### Four Core Modules

#### 1. API Layer (500+ lines)
**Purpose:** Expose all models and systems via REST API and WebSocket

**FastAPI Endpoints:**

```
Signals:
  POST   /api/v1/signals/generate
  GET    /api/v1/signals/latest
  GET    /api/v1/signals/history
  
Portfolio:
  POST   /api/v1/portfolio/construct
  GET    /api/v1/portfolio/{portfolio_id}
  POST   /api/v1/portfolio/rebalance
  GET    /api/v1/portfolio/{portfolio_id}/positions
  
Positions:
  POST   /api/v1/positions/update
  GET    /api/v1/positions
  GET    /api/v1/positions/{position_id}
  
Risk:
  GET    /api/v1/risk/metrics
  GET    /api/v1/risk/drawdown
  POST   /api/v1/hedge/optimize
  
Attribution:
  GET    /api/v1/attribution/report
  GET    /api/v1/attribution/{portfolio_id}
  
Health:
  GET    /api/v1/health
  GET    /api/v1/metrics
```

**WebSocket Streams:**
```
Real-time:
  ws://api.arthalens.com/ws/signals
  ws://api.arthalens.com/ws/portfolio
  ws://api.arthalens.com/ws/risk
  ws://api.arthalens.com/ws/alerts
```

**Features:**
- Request validation (Pydantic models)
- Authentication (JWT)
- Rate limiting (120 req/min per user)
- Error handling with standard HTTP status codes
- CORS configuration
- API versioning

**Example Implementation:**

```python
from fastapi import FastAPI, WebSocket, Depends
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="ArthaLens API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://arthalens.example.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Signal endpoints
@app.post("/api/v1/signals/generate")
async def generate_signal(
    request: SignalRequest,
    user: User = Depends(get_current_user)
) -> SignalResponse:
    """Generate trading signal for given instrument."""
    signal = signal_service.generate(request.symbol)
    return SignalResponse(
        symbol=request.symbol,
        signal=signal.direction,
        confidence=signal.confidence,
        timestamp=datetime.utcnow()
    )

@app.websocket("/ws/signals")
async def websocket_signals(websocket: WebSocket):
    """Real-time signal stream."""
    await websocket.accept()
    try:
        while True:
            signal = await signal_service.next_signal()
            await websocket.send_json(signal.dict())
    except Exception as e:
        await websocket.close(code=1000)

# Portfolio endpoints
@app.post("/api/v1/portfolio/construct")
async def construct_portfolio(
    request: PortfolioRequest,
    user: User = Depends(get_current_user)
) -> PortfolioResponse:
    """Construct optimal portfolio."""
    portfolio = portfolio_service.construct(
        symbols=request.symbols,
        constraints=request.constraints,
        risk_level=request.risk_level
    )
    return PortfolioResponse(
        portfolio_id=portfolio.id,
        positions=portfolio.positions,
        metrics=portfolio.metrics
    )

# Risk endpoints
@app.get("/api/v1/risk/metrics")
async def get_risk_metrics(
    portfolio_id: str,
    user: User = Depends(get_current_user)
) -> RiskMetricsResponse:
    """Get current risk metrics."""
    portfolio = portfolio_service.get(portfolio_id)
    metrics = risk_service.calculate_metrics(portfolio)
    return RiskMetricsResponse(
        var_95=metrics.var_95,
        cvar_95=metrics.cvar_95,
        volatility=metrics.volatility,
        sharpe_ratio=metrics.sharpe_ratio,
        max_drawdown=metrics.max_drawdown
    )
```

---

#### 2. Scheduler (300+ lines)
**Purpose:** Automate recurring tasks (signal generation, rebalancing, monitoring)

**Scheduled Tasks:**

```python
# Hourly: Generate new signals
@schedule_task("0 * * * *")  # Every hour
async def generate_signals_hourly():
    """Generate trading signals for all tracked symbols."""
    symbols = get_tracked_symbols()
    for symbol in symbols:
        signal = signal_service.generate(symbol)
        signal_repo.save(signal)
        await notify_subscribers(signal)

# Daily: Rebalance portfolios
@schedule_task("0 15 * * *")  # 3 PM daily
async def rebalance_portfolios_daily():
    """Rebalance all portfolios that need it."""
    portfolios = portfolio_repo.get_all()
    for portfolio in portfolios:
        if rebalancer.should_rebalance(portfolio):
            new_weights = rebalancer.rebalance(portfolio)
            portfolio_repo.update(portfolio.id, new_weights)
            notify_user(portfolio.user_id, "Portfolio rebalanced")

# Every 5 minutes: Monitor risk
@schedule_task("*/5 * * * *")  # Every 5 minutes
async def monitor_risk_continuous():
    """Monitor portfolio risk metrics."""
    portfolios = portfolio_repo.get_all()
    for portfolio in portfolios:
        metrics = risk_service.calculate_metrics(portfolio)
        
        # Check limits
        if metrics.var_95 > portfolio.var_limit:
            alert_service.create_alert(
                portfolio.id,
                "RISK_LIMIT_EXCEEDED",
                f"VaR exceeded: {metrics.var_95}"
            )
        
        # Check drawdown
        if metrics.max_drawdown < -0.20:  # 20% drawdown
            alert_service.create_alert(
                portfolio.id,
                "DRAWDOWN_ALERT",
                f"Drawdown: {metrics.max_drawdown:.1%}"
            )

# Weekly: Attribution analysis
@schedule_task("0 10 * * 1")  # Monday 10 AM
async def attribution_weekly():
    """Generate weekly performance attribution."""
    portfolios = portfolio_repo.get_all()
    for portfolio in portfolios:
        report = attribution_service.generate_report(
            portfolio_id=portfolio.id,
            period_days=7
        )
        report_repo.save(report)
        notify_user(portfolio.user_id, "Weekly attribution ready")

# Daily: Model retraining
@schedule_task("23 00 * * *")  # 11 PM daily
async def retrain_models_daily():
    """Retrain models with latest data."""
    # Train signal models
    signal_model = train_signal_model()
    
    # Train portfolio model
    portfolio_model = train_portfolio_model()
    
    # Compare with current models
    signal_metrics = evaluate_model(signal_model)
    if signal_metrics.accuracy > current_signal_model.accuracy:
        promote_model(signal_model)
    
    # Save to model registry
    model_repo.save(signal_model)
    model_repo.save(portfolio_model)
```

**Implementation:**

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

class TaskScheduler:
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
    
    def start(self):
        """Start the scheduler."""
        self.add_jobs()
        self.scheduler.start()
    
    def add_jobs(self):
        """Register all scheduled tasks."""
        self.scheduler.add_job(
            generate_signals_hourly,
            CronTrigger(minute=0),
            id='generate_signals_hourly',
            name='Generate signals',
            max_instances=1
        )
        
        self.scheduler.add_job(
            rebalance_portfolios_daily,
            CronTrigger(hour=15, minute=0),
            id='rebalance_portfolios_daily',
            name='Daily rebalancing',
            max_instances=1
        )
        
        self.scheduler.add_job(
            monitor_risk_continuous,
            CronTrigger(minute='*/5'),
            id='monitor_risk_continuous',
            name='Risk monitoring',
            max_instances=1
        )
```

---

#### 3. Monitoring & Alerting (400+ lines)
**Purpose:** Track system health, performance, and trigger alerts

**Features:**

```python
class AlertService:
    """Manage alerts across the system."""
    
    def create_alert(
        self,
        portfolio_id: str,
        alert_type: str,
        message: str,
        severity: str = "INFO"
    ) -> Alert:
        """Create and dispatch alert."""
        alert = Alert(
            portfolio_id=portfolio_id,
            alert_type=alert_type,
            message=message,
            severity=severity,
            created_at=datetime.utcnow()
        )
        
        # Save to database
        alert_repo.save(alert)
        
        # Dispatch based on severity
        if severity == "CRITICAL":
            self.send_slack(alert)
            self.send_email(alert)
        elif severity == "WARNING":
            self.send_slack(alert)
        
        # Broadcast via WebSocket
        self.broadcast_alert(alert)
        
        return alert

class MetricsService:
    """Track system metrics for monitoring."""
    
    def collect_metrics(self) -> SystemMetrics:
        """Collect current system metrics."""
        return SystemMetrics(
            # API metrics
            api_requests_per_minute=self.get_request_count(),
            api_error_rate=self.get_error_rate(),
            api_p95_latency=self.get_p95_latency(),
            
            # ML metrics
            signal_accuracy=self.get_signal_accuracy(),
            model_drift_detected=self.detect_drift(),
            models_in_production=self.count_models(),
            
            # Portfolio metrics
            total_aum=self.get_total_aum(),
            avg_portfolio_return=self.get_avg_return(),
            portfolios_at_risk=self.count_at_risk(),
            
            # System metrics
            database_connections=self.get_db_connections(),
            memory_usage=self.get_memory_usage(),
            cpu_usage=self.get_cpu_usage(),
            
            timestamp=datetime.utcnow()
        )

class PerformanceTracker:
    """Track performance against benchmarks."""
    
    def calculate_performance(self, portfolio: Portfolio):
        """Calculate portfolio performance."""
        performance = {
            'daily_return': self.calculate_return(portfolio, period='1D'),
            'weekly_return': self.calculate_return(portfolio, period='1W'),
            'monthly_return': self.calculate_return(portfolio, period='1M'),
            'ytd_return': self.calculate_return(portfolio, period='YTD'),
            
            'sharpe_ratio': self.calculate_sharpe(portfolio),
            'sortino_ratio': self.calculate_sortino(portfolio),
            'calmar_ratio': self.calculate_calmar(portfolio),
            
            'vs_benchmark': self.calculate_vs_benchmark(portfolio),
            'tracking_error': self.calculate_tracking_error(portfolio),
            'information_ratio': self.calculate_information_ratio(portfolio),
        }
        return performance

class AlertTrigger:
    """Define alert triggers."""
    
    ALERT_CONDITIONS = {
        'DRAWDOWN_ALERT': lambda p: p.max_drawdown < -0.20,
        'RISK_LIMIT_EXCEEDED': lambda p: p.var_95 > p.var_limit,
        'SIGNAL_ANOMALY': lambda s: s.confidence < 0.5 and s.is_unusual(),
        'DRIFT_DETECTED': lambda m: m.performance_degradation > 0.05,
        'MODEL_FAILURE': lambda m: m.error_rate > 0.10,
        'API_ERROR_SPIKE': lambda a: a.error_rate > 0.05,
        'HIGH_LATENCY': lambda a: a.p95_latency > 1000,  # ms
    }
    
    def check_all(self):
        """Check all alert conditions."""
        for trigger_name, condition in self.ALERT_CONDITIONS.items():
            # Implementation...
```

**Alert Channels:**

```python
class SlackNotifier:
    """Send alerts to Slack."""
    
    async def send(self, alert: Alert):
        """Send alert to Slack."""
        message = {
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*{alert.severity}: {alert.alert_type}*\n{alert.message}"
                    }
                },
                {
                    "type": "context",
                    "elements": [
                        {"type": "mrkdwn", "text": f"Portfolio: {alert.portfolio_id}"},
                        {"type": "mrkdwn", "text": f"Time: {alert.created_at}"},
                    ]
                }
            ]
        }
        await self.webhook.post(json=message)

class EmailNotifier:
    """Send alerts via email."""
    
    async def send(self, alert: Alert):
        """Send alert email."""
        # Implementation...

class DashboardMetrics:
    """Update dashboard with metrics."""
    
    async def update(self, metrics: SystemMetrics):
        """Push metrics to dashboard."""
        # Broadcast via WebSocket
        await self.broadcast({
            'type': 'metrics',
            'data': metrics.dict(),
            'timestamp': datetime.utcnow()
        })
```

---

#### 4. Logging & Audit (300+ lines)
**Purpose:** Complete audit trail for compliance and debugging

**Logging Levels:**

```python
class AuditLogger:
    """Log all system events for audit trail."""
    
    async def log_signal(self, signal: TradingSignal, user: User):
        """Log signal generation."""
        await self.append_to_audit_log({
            'event_type': 'SIGNAL_GENERATED',
            'signal_id': signal.id,
            'symbol': signal.symbol,
            'direction': signal.direction,
            'confidence': signal.confidence,
            'timestamp': datetime.utcnow(),
            'user_id': user.id,
        })
    
    async def log_trade(self, trade: Trade, user: User):
        """Log trade execution."""
        await self.append_to_audit_log({
            'event_type': 'TRADE_EXECUTED',
            'trade_id': trade.id,
            'portfolio_id': trade.portfolio_id,
            'symbol': trade.symbol,
            'quantity': trade.quantity,
            'price': trade.price,
            'side': trade.side,
            'timestamp': trade.execution_time,
            'user_id': user.id,
        })
    
    async def log_rebalance(self, portfolio: Portfolio, old_weights: Dict, new_weights: Dict):
        """Log rebalancing."""
        await self.append_to_audit_log({
            'event_type': 'REBALANCE',
            'portfolio_id': portfolio.id,
            'old_weights': old_weights,
            'new_weights': new_weights,
            'costs': portfolio.rebalance_costs,
            'timestamp': datetime.utcnow(),
        })
    
    async def log_risk_alert(self, alert: Alert):
        """Log risk alert."""
        await self.append_to_audit_log({
            'event_type': 'RISK_ALERT',
            'alert_id': alert.id,
            'portfolio_id': alert.portfolio_id,
            'alert_type': alert.alert_type,
            'severity': alert.severity,
            'timestamp': datetime.utcnow(),
        })
    
    async def log_model_promotion(self, model: MLModel):
        """Log model promotion."""
        await self.append_to_audit_log({
            'event_type': 'MODEL_PROMOTED',
            'model_id': model.id,
            'model_type': model.type,
            'accuracy': model.accuracy,
            'promoted_from': model.promoted_from,
            'timestamp': datetime.utcnow(),
        })

class ComplianceReporter:
    """Generate compliance reports."""
    
    def generate_monthly_report(self, portfolio: Portfolio) -> ComplianceReport:
        """Generate monthly compliance report."""
        return ComplianceReport(
            period_start=date.today().replace(day=1),
            period_end=date.today(),
            
            # Trading activity
            total_trades=self.count_trades(portfolio),
            total_volume=self.sum_volume(portfolio),
            avg_win_rate=self.calculate_win_rate(portfolio),
            
            # Risk metrics
            avg_sharpe=self.calculate_avg_sharpe(portfolio),
            max_drawdown=self.get_max_drawdown(portfolio),
            var_95_avg=self.calculate_avg_var(portfolio),
            
            # Compliance
            margin_violations=self.count_margin_violations(portfolio),
            concentration_violations=self.count_concentration_violations(portfolio),
            leverage_violations=self.count_leverage_violations(portfolio),
            
            # Audit trail
            audit_log=self.get_audit_log(portfolio),
        )
```

**Usage:**

```python
logger = AuditLogger()

# Log events
await logger.log_signal(signal, user)
await logger.log_trade(trade, user)
await logger.log_rebalance(portfolio, old_weights, new_weights)

# Generate reports
report = reporter.generate_monthly_report(portfolio)
```

---

## Tests (15+)

### API Tests (8):
```python
def test_signal_endpoint_valid_request()
def test_signal_endpoint_rate_limiting()
def test_portfolio_construct_endpoint()
def test_portfolio_rebalance_endpoint()
def test_risk_metrics_endpoint()
def test_hedge_optimize_endpoint()
def test_websocket_signal_stream()
def test_api_authentication()
```

### Scheduler Tests (3):
```python
def test_scheduler_starts_successfully()
def test_signal_generation_scheduled_hourly()
def test_rebalancing_scheduled_daily()
```

### Alert Tests (4):
```python
def test_drawdown_alert_triggered()
def test_risk_alert_dispatched()
def test_alert_slack_notification()
def test_alert_email_notification()
```

---

## Integration Points

### From Phase 8 (Risk):
- Risk metrics calculations
- Drawdown management
- Hedge optimization

### From Phase 7 (Portfolio):
- Portfolio construction
- Rebalancing logic
- Position tracking

### From Phase 6 (Signals):
- Signal generation
- Signal validation

### From Phase 5 (News):
- Event ingestion
- Sentiment data

### From Phase 2 (ML):
- Model predictions
- Model training

---

## Deployment Checklist

Before deploying Phase 9 to production:

### Code Quality:
- [ ] All tests passing
- [ ] Type hints 95%+
- [ ] No security warnings
- [ ] Load testing completed

### Infrastructure:
- [ ] Database ready
- [ ] Cache layer configured
- [ ] Message queue setup (for alerts)
- [ ] Logging aggregation ready

### Configuration:
- [ ] API keys configured
- [ ] Slack/Email integration tested
- [ ] Rate limits configured
- [ ] CORS properly set

### Monitoring:
- [ ] Prometheus metrics configured
- [ ] Grafana dashboards created
- [ ] Alert channels tested
- [ ] Logging aggregation working

### Security:
- [ ] JWT secrets rotated
- [ ] API rate limits active
- [ ] Input validation enabled
- [ ] Security headers configured

### Documentation:
- [ ] API documentation (Swagger/OpenAPI)
- [ ] Deployment playbook ready
- [ ] Operations manual complete
- [ ] On-call runbook prepared

---

## Final Project Statistics

After Phase 9 completion:

| Metric | Value |
|--------|-------|
| Total LOC | 19,400+ |
| Production Code | 15,900+ |
| Test Code | 3,500+ |
| Modules | 35+ |
| API Endpoints | 15+ |
| Integration Tests | 230+ |
| Type Hints | 97%+ |
| Documentation | 30,000+ words |

---

## Success Criteria

Phase 9 is complete when:

✅ All 15+ API endpoints working  
✅ All 15+ tests passing  
✅ WebSocket streams live  
✅ Scheduler running all tasks  
✅ Alerts dispatching correctly  
✅ Full audit trail logging  
✅ <100ms API latency  
✅ <0.1% error rate  
✅ All 230+ project tests passing  
✅ Type hints 97%+  

---

## Ready to Begin?

Phase 9 is fully designed and ready for implementation. Expected duration: 2-3 hours direct implementation (same approach as Phase 8: no workflows).

**Next Steps:**
1. Confirm readiness to start Phase 9
2. Begin with API layer (FastAPI endpoints)
3. Implement scheduler (APScheduler)
4. Add monitoring & alerts
5. Implement logging & audit trail
6. Run full test suite
7. Final project completion: 19,400+ LOC, 230+ tests, 100% passing

