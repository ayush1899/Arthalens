"""Causal research diagnostics. All times refer to ordered trading sessions."""

import os
from pathlib import Path

import numpy as np


def filtered_regimes(prices, train_end):
    """Two-state Gaussian HMM fitted by Baum-Welch on a fixed prefix only."""
    x = np.diff(np.log(prices)) * 100
    fit = x[:train_end]
    if fit.size < 20 or np.std(fit) < 1e-6:
        raise ValueError("Insufficient return variation for HMM")
    transition = np.array([[0.95, 0.05], [0.05, 0.95]])
    mean = np.zeros(2)
    sd = np.std(fit) * np.array([0.6, 1.6])

    def forward(values):
        emissions = np.exp(-0.5 * ((values[:, None] - mean) / sd) ** 2) / sd + 1e-100
        filt = np.empty_like(emissions)
        prev = np.array([0.5, 0.5])
        for i, likelihood in enumerate(emissions):
            current = (prev @ transition) * likelihood
            prev = filt[i] = current / current.sum()
        return filt, emissions

    for _ in range(12):
        filt, _ = forward(fit)
        posterior = filt.copy()
        counts = np.full((2, 2), 0.1)
        for i in range(len(fit) - 2, -1, -1):
            joint = filt[i, :, None] * transition
            joint *= posterior[i + 1] / joint.sum(axis=0)
            counts += joint
            posterior[i] = joint.sum(axis=1)
        transition = counts / counts.sum(axis=1, keepdims=True)
        mass = posterior.sum(axis=0).clip(1e-10)
        mean = fit @ posterior / mass
        sd = np.sqrt((((fit[:, None] - mean) ** 2) * posterior).sum(axis=0) / mass).clip(0.001)
    probs, _ = forward(x)
    return np.r_[0.5, probs[:, sd.argmax()]], sd.min(), sd.max()


def online_blend(high, predictions, outcomes, ids, horizon):
    """Update conditional errors only after the earlier return has matured."""
    error = np.full((2, predictions.shape[1]), 0.01)
    weights = []
    cursor = 0
    for i, day in enumerate(ids):
        while cursor < i and ids[cursor] + horizon < day:
            p = high[ids[cursor]]
            gain = 0.1 * np.array([[1 - p], [p]])
            error += gain * (abs(predictions[cursor] - outcomes[cursor]) - error)
            cursor += 1
        inv = 1 / np.maximum(np.array([1 - high[day], high[day]]) @ error, 1e-6)
        weights.append(0.9 * inv / inv.sum() + 0.1 / len(inv))
    return np.asarray(weights)


def chronos_forecasts(prices, ids, horizon, pipeline=None):
    """Use local weights only. Each context excludes all future closes."""
    import pandas as pd

    if pipeline is None:
        path = os.getenv("BMA_CHRONOS2_PATH")
        if not path or not Path(path).is_dir():
            raise ValueError("Set BMA_CHRONOS2_PATH to local amazon/chronos-2 weights")
        import torch
        from chronos import Chronos2Pipeline

        device = "cuda" if torch.cuda.is_available() and torch.cuda.mem_get_info()[0] > 3 * 1024**3 else "cpu"
        pipeline = Chronos2Pipeline.from_pretrained(path, device_map=device, local_files_only=True)
    values = []
    for i in ids:
        history = prices[max(0, i - 511) : i + 1]
        context = pd.DataFrame(
            {"id": "close", "timestamp": pd.date_range("2000-01-01", periods=len(history)), "target": history}
        )
        frame = pipeline.predict_df(
            context,
            prediction_length=horizon,
            quantile_levels=[0.1, 0.5, 0.9],
            id_column="id",
            timestamp_column="timestamp",
            target="target",
        )
        values.append(frame.iloc[-1][["0.1", "0.5", "0.9"]].to_numpy(dtype=float) / prices[i] - 1)
    q = np.asarray(values)
    if not np.isfinite(q).all() or (np.diff(q, axis=1) < 0).any():
        raise ValueError("Invalid Chronos output")
    actual = prices[ids + horizon] / prices[ids] - 1
    return {
        "status": "evaluated",
        "test_rows": len(ids),
        "median_mae": float(abs(q[:, 1] - actual).mean()),
        "naive_mae": float(abs(actual).mean()),
        "coverage_80": float(((actual >= q[:, 0]) & (actual <= q[:, 2])).mean()),
    }


def tft_forecasts(features, prices, train, test, horizon, epochs=5):
    """Single instrument TFT with variable selection, gated residuals and causal attention."""
    import torch
    from torch import nn

    class Gated(nn.Module):
        def __init__(self):
            super().__init__()
            self.net = nn.Sequential(nn.Linear(16, 16), nn.ELU(), nn.Linear(16, 32), nn.GLU())
            self.norm = nn.LayerNorm(16)

        def forward(self, x):
            return self.norm(x + self.net(x))

    class Fusion(nn.Module):
        def __init__(self, n):
            super().__init__()
            self.selection = nn.Sequential(nn.Linear(n, 16), nn.ELU(), nn.Linear(16, n), nn.Softmax(dim=-1))
            self.embedding = nn.Parameter(torch.randn(n, 16) * 0.1)
            self.encoder = nn.LSTM(16, 16, batch_first=True)
            self.decoder = nn.LSTM(16, 16, batch_first=True)
            self.step = nn.Embedding(horizon, 16)
            self.local = Gated()
            self.attention = nn.MultiheadAttention(16, 1, batch_first=True)
            self.out = nn.Sequential(Gated(), nn.Linear(16, 3))

        def forward(self, x):
            embedded = (x * self.selection(x)) @ self.embedding
            memory, state = self.encoder(embedded)
            future, _ = self.decoder(self.step.weight.expand(len(x), -1, -1), state)
            z = self.local(torch.cat([memory + embedded, future], dim=1))
            mask = torch.ones(len(z[0]), len(z[0]), dtype=torch.bool, device=x.device).triu(1)
            attention, _ = self.attention(z, z, z, attn_mask=mask, need_weights=False)
            return self.out((attention + z)[:, -horizon:])

    if max(train) + horizon >= min(test):
        raise ValueError("Training labels overlap evaluation")
    train = train[train >= 19]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    z = (features - features[train].mean(0)) / features[train].std(0).clip(1e-6)

    def batch(ids):
        return torch.tensor(z[ids[:, None] + np.arange(-19, 1)], dtype=torch.float32, device=device)

    target = (prices[train[:, None] + np.arange(1, horizon + 1)] / prices[train, None] - 1) * 100
    y = torch.tensor(target, dtype=torch.float32, device=device)
    levels = torch.tensor([0.05, 0.5, 0.95], device=device)
    with torch.random.fork_rng():
        torch.manual_seed(42)
        model = Fusion(features.shape[1]).to(device)
        opt = torch.optim.Adam(model.parameters(), lr=0.003)
        for _ in range(epochs):
            for j in range(0, len(train), 32):
                opt.zero_grad()
                diff = y[j : j + 32, :, None] - model(batch(train[j : j + 32]))
                torch.maximum(levels * diff, (levels - 1) * diff).mean().backward()
                nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
        model.eval()
        with torch.inference_mode():
            pred = torch.cat([model(batch(test[i : i + 64]))[:, -1] for i in range(0, len(test), 64)])
            return np.sort(pred.cpu().numpy() / 100, axis=1)
