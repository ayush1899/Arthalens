# Data Integrity & Quality Standards

## 1. Market Data Validation

### OHLCV Data Checks
Every market quote must pass:

```python
def validate_market_quote(quote: Dict) -> ValidationResult:
    errors = []
    
    # 1. Required fields present
    for field in ['timestamp', 'open', 'high', 'low', 'close', 'volume']:
        if field not in quote or quote[field] is None:
            errors.append(f"Missing required field: {field}")
    
    # 2. OHLC ordering
    if not (quote['low'] <= quote['open'] <= quote['high']):
        errors.append("Open not between low and high")
    if not (quote['low'] <= quote['close'] <= quote['high']):
        errors.append("Close not between low and high")
    if quote['high'] < quote['low']:
        errors.append("High is less than low")
    
    # 3. Realistic values
    if quote['volume'] < 0:
        errors.append("Volume is negative")
    if quote['open'] <= 0 or quote['close'] <= 0:
        errors.append("Price is zero or negative")
    
    # 4. Price sanity checks
    max_move_percent = 0.20  # 20% max move
    if quote['open'] > 0:
        high_move = abs(quote['high'] - quote['open']) / quote['open']
        low_move = abs(quote['low'] - quote['open']) / quote['open']
        if high_move > max_move_percent or low_move > max_move_percent:
            errors.append(f"Extreme price move: {max(high_move, low_move):.1%}")
    
    # 5. Timestamp validity
    if not is_valid_datetime(quote['timestamp']):
        errors.append("Invalid timestamp")
    
    return ValidationResult(passed=len(errors) == 0, errors=errors)
```

### Duplicate Detection
```python
def detect_duplicates(quotes: List[Dict]) -> List[int]:
    """Return indices of duplicate quotes."""
    seen = {}
    duplicates = []
    
    for i, quote in enumerate(quotes):
        key = (quote['timestamp'], quote['open'], quote['close'])
        if key in seen:
            duplicates.append(i)
        else:
            seen[key] = i
    
    return duplicates
```

### Missing Data Detection
```python
def detect_missing_bars(quotes: List[Dict], expected_freq: str) -> List[Dict]:
    """Return gaps in time series."""
    gaps = []
    
    for i in range(1, len(quotes)):
        prev_time = quotes[i-1]['timestamp']
        curr_time = quotes[i]['timestamp']
        expected_next = get_next_bar_time(prev_time, expected_freq)
        
        if curr_time != expected_next:
            gaps.append({
                'missing_from': prev_time,
                'missing_to': curr_time,
                'bar_count': calculate_bar_count(prev_time, curr_time, expected_freq)
            })
    
    return gaps
```

## 2. Feature Data Validation

### No NaN Policy
```python
def validate_no_nans(features: np.ndarray, feature_names: List[str]):
    """Ensure no NaN values in features."""
    for i, name in enumerate(feature_names):
        if np.any(np.isnan(features[:, i])):
            nan_count = np.sum(np.isnan(features[:, i]))
            raise ValueError(f"Feature '{name}' has {nan_count} NaN values")
```

### Outlier Detection & Handling
```python
def detect_outliers(values: np.ndarray, method: str = 'iqr') -> np.ndarray:
    """Return boolean mask of outliers."""
    if method == 'iqr':
        Q1 = np.percentile(values, 25)
        Q3 = np.percentile(values, 75)
        IQR = Q3 - Q1
        lower = Q1 - 1.5 * IQR
        upper = Q3 + 1.5 * IQR
        return (values < lower) | (values > upper)
    
    elif method == 'zscore':
        z_scores = np.abs(scipy.stats.zscore(values))
        return z_scores > 3
    
    elif method == 'mad':
        median = np.median(values)
        mad = np.median(np.abs(values - median))
        modified_z_scores = 0.6745 * (values - median) / mad
        return np.abs(modified_z_scores) > 3.5
```

### Feature Range Validation
```python
FEATURE_RANGES = {
    'rsi_14': (0, 100),
    'volume_ratio': (0, None),  # Can be very high
    'volatility': (0, None),
    'momentum': (-1, 1),  # Log returns
    'sma_gap': (-1, 1),  # Percentage gap
}

def validate_feature_ranges(features: Dict[str, float]):
    """Check features are within expected ranges."""
    errors = []
    
    for name, value in features.items():
        if name not in FEATURE_RANGES:
            continue
        
        lower, upper = FEATURE_RANGES[name]
        
        if lower is not None and value < lower:
            errors.append(f"{name} below minimum {lower}: {value}")
        if upper is not None and value > upper:
            errors.append(f"{name} above maximum {upper}: {value}")
    
    return errors
```

## 3. Fundamental Data Quality

### Company Metrics Validation
```python
def validate_fundamental_data(company: Dict) -> List[str]:
    """Validate fundamental data quality."""
    errors = []
    
    # Check required fields
    required = ['pe_ratio', 'pb_ratio', 'roe', 'debt_to_equity']
    for field in required:
        if field not in company:
            errors.append(f"Missing: {field}")
        elif company[field] is None:
            errors.append(f"Null value: {field}")
        elif company[field] < 0:
            errors.append(f"Negative {field}: {company[field]}")
    
    # Consistency checks
    if company.get('market_cap', 0) <= 0:
        errors.append("Invalid market cap")
    
    if company.get('pe_ratio', 0) > 1000:  # Unrealistic P/E
        errors.append(f"Unrealistic P/E ratio: {company['pe_ratio']}")
    
    if company.get('debt_to_equity', 0) > 100:  # Extreme leverage
        errors.append(f"Extreme debt ratio: {company['debt_to_equity']}")
    
    return errors
```

## 4. News & Event Data Quality

### Source Verification
```python
TRUSTED_SOURCES = {
    'nse_announcements': {'domain': 'nseindia.com', 'official': True},
    'bse_announcements': {'domain': 'bseindia.com', 'official': True},
    'sebi': {'domain': 'sebi.gov.in', 'official': True},
    'reuters': {'domain': 'reuters.com', 'licensed': True},
    'bloomberg': {'domain': 'bloomberg.com', 'licensed': True},
}

def verify_news_source(url: str) -> bool:
    """Check if URL is from trusted source."""
    parsed_url = urlparse(url)
    domain = parsed_url.netloc
    
    for source_name, metadata in TRUSTED_SOURCES.items():
        if domain in metadata.get('domain', ''):
            return True
    
    return False
```

### Sentiment Score Validation
```python
def validate_sentiment_score(score: float) -> bool:
    """Validate sentiment score is properly calibrated."""
    # Score should be -1 to +1
    if not (-1 <= score <= 1):
        return False
    
    # Score should not be exactly at extremes unless very certain
    if abs(score) == 1.0:
        return False  # Flag for review
    
    return True
```

## 5. Portfolio Data Integrity

### Transaction Validation
```python
def validate_transaction(txn: Dict) -> List[str]:
    """Validate portfolio transaction."""
    errors = []
    
    # Required fields
    for field in ['date', 'symbol', 'quantity', 'price']:
        if field not in txn or txn[field] is None:
            errors.append(f"Missing: {field}")
    
    # Logical checks
    if txn['quantity'] <= 0:
        errors.append(f"Non-positive quantity: {txn['quantity']}")
    
    if txn['price'] <= 0:
        errors.append(f"Non-positive price: {txn['price']}")
    
    if txn['date'] > datetime.now():
        errors.append(f"Future transaction date: {txn['date']}")
    
    return errors
```

### Portfolio Consistency
```python
def validate_portfolio_consistency(holdings: List[Dict]) -> List[str]:
    """Ensure portfolio holdings are consistent."""
    errors = []
    
    # Sum of allocations should be ~100%
    total_allocation = sum(h.get('allocation_pct', 0) for h in holdings)
    if not (99 <= total_allocation <= 101):
        errors.append(f"Allocations sum to {total_allocation}%, expected 100%")
    
    # No duplicate holdings
    symbols = [h['symbol'] for h in holdings]
    if len(symbols) != len(set(symbols)):
        errors.append("Duplicate symbols in portfolio")
    
    # Positive quantities
    for h in holdings:
        if h['quantity'] < 0:
            errors.append(f"Negative quantity for {h['symbol']}")
    
    return errors
```

## 6. Forecast & Prediction Data

### Prediction Validation
```python
def validate_prediction(prediction: Dict) -> List[str]:
    """Validate prediction data quality."""
    errors = []
    
    # Signal must be valid
    valid_signals = ['bullish_research_signal', 'bearish_research_signal', 
                    'neutral', 'insufficient_confidence']
    if prediction['signal'] not in valid_signals:
        errors.append(f"Invalid signal: {prediction['signal']}")
    
    # Probabilities must sum to 1
    probs = [prediction.get('prob_up', 0), 
             prediction.get('prob_down', 0),
             prediction.get('prob_neutral', 0)]
    total_prob = sum(probs)
    if not (0.99 <= total_prob <= 1.01):
        errors.append(f"Probabilities sum to {total_prob}, expected 1.0")
    
    # Individual probabilities must be in [0, 1]
    for i, prob in enumerate(probs):
        if not (0 <= prob <= 1):
            errors.append(f"Probability out of range: {prob}")
    
    # Price targets should be reasonable
    if prediction.get('price_target_high', 0) < prediction.get('price_target_low', 0):
        errors.append("Price target high < low")
    
    # Timestamp checks
    if prediction['created_at'] > datetime.utcnow():
        errors.append("Future prediction timestamp")
    
    return errors
```

### Outcome Matching
```python
def validate_outcome_matching(prediction: Dict, outcome: Dict) -> List[str]:
    """Validate that outcome matches prediction."""
    errors = []
    
    # Same instrument
    if prediction['instrument_id'] != outcome['instrument_id']:
        errors.append("Outcome instrument mismatch")
    
    # Outcome timestamp after prediction
    if outcome['evaluated_at'] <= prediction['created_at']:
        errors.append("Outcome evaluated before prediction created")
    
    # Outcome timestamp within prediction horizon
    max_horizon = get_horizon_seconds(prediction['horizon'])
    actual_horizon = (outcome['evaluated_at'] - prediction['created_at']).total_seconds()
    if actual_horizon > max_horizon * 1.1:  # Allow 10% buffer for processing
        errors.append(f"Outcome evaluated outside horizon window")
    
    return errors
```

## 7. Data Quality Monitoring

### Quality Score Calculation
```python
def calculate_data_quality_score(data: Dict) -> float:
    """
    Calculate overall data quality score 0-100.
    
    Factors:
    - Completeness (no missing values)
    - Validity (passes validation)
    - Timeliness (fresh data)
    - Consistency (no contradictions)
    - Accuracy (matches source, spot checks)
    """
    score = 100.0
    
    # Completeness: -20 per missing field
    missing_count = sum(1 for v in data.values() if v is None)
    score -= min(20, missing_count * 5)
    
    # Validity: -15 for validation errors
    validation_errors = validate_data(data)
    score -= min(15, len(validation_errors) * 3)
    
    # Timeliness: -10 if stale (>1 day old)
    if is_stale(data, hours=24):
        score -= 10
    
    # Consistency: -15 if conflicts detected
    consistency_issues = detect_consistency_issues(data)
    score -= min(15, len(consistency_issues) * 5)
    
    return max(0, score)
```

## 8. Audit Trail & Provenance

### Immutable Record Storage
```python
def store_with_provenance(data: Dict, provider: str, source_url: str, 
                          delay_seconds: int, license_type: str):
    """Store data with complete provenance."""
    record = {
        'data': data,
        'provenance': {
            'provider_name': provider,
            'source_url': source_url,
            'retrieved_at': datetime.utcnow().isoformat(),
            'market_timestamp': data.get('timestamp'),
            'data_delay_seconds': delay_seconds,
            'license_type': license_type,  # 'demo', 'delayed', 'live'
            'quality_score': calculate_data_quality_score(data),
            'validation_passed': validate_data(data) == [],
        },
        'stored_at': datetime.utcnow().isoformat(),
        'storage_version': 'v1',
    }
    
    # Store immutably
    db.session.add(DataRecord(**record))
    db.session.commit()
```

## 9. Data Governance Policies

### Retention Policy
```
Real-time data:          Keep 2 years
Daily data (OHLCV):      Keep 10 years minimum
Fundamental data:        Keep 5 years minimum
Predictions:             Keep indefinitely
Forecasts & outcomes:    Keep indefinitely (audit trail)
News/events:             Keep 5 years
Market regimes:          Keep 10 years
Model training data:     Keep 1 year after model retirement
```

### Access Controls
```
Real-time market data:   Only authenticated users
Historical data:         Public (non-licensed sources)
Fundamental data:        Subscriber level
Predictions:             Authenticated users only
Model metadata:          Public (transparency)
Model training data:     Internal only
```

## 10. Data Quality Report Template

```
DATA QUALITY REPORT - {DATE}

1. Market Data
   - Quotes ingested: {count}
   - Duplicates detected: {count}
   - Validation failures: {count}
   - Average quality score: {score}%
   - Stale data alerts: {count}

2. Feature Data
   - Features generated: {count}
   - NaN values: {count}
   - Outliers detected: {count}
   - Feature coverage: {pct}%

3. Fundamental Data
   - Companies updated: {count}
   - Validation failures: {count}
   - Data age (average): {days} days
   - Missing fields: {count}

4. News & Events
   - Articles ingested: {count}
   - Duplicates removed: {count}
   - Sentiment failures: {count}
   - Verified sources: {pct}%

5. Portfolio Data
   - Transactions: {count}
   - Consistency issues: {count}
   - Total AUM tracked: ₹{amount}

6. Overall Assessment
   - Score: {score}/100
   - Status: {status} (excellent/good/fair/poor)
   - Action items: {list}
```

