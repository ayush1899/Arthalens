"""Explainable forecasting engine (pure-Python, no hard scientific deps).

All feature construction is point-in-time safe: features at time t use only data
available at or before t, and targets use strictly future bars only as labels
during training. This prevents look-ahead and target leakage by construction.
"""
