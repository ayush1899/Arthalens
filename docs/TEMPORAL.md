# Chronological model research

The authenticated endpoint `/api/forecast/research-benchmarks/{symbol}` evaluates research candidates without promoting them. The split is chronological. Training examples with labels reaching the test window are removed. Each test forecast can see the current session close.

* The two-state Gaussian HMM learns on the training prefix. Filtered probabilities refer to the higher-volatility state. Subsequent test observations do not revise earlier probabilities.
* The compact single-instrument Temporal Fusion Transformer uses 20 sessions, variable selection, recurrent encoder and decoder, learned horizon embeddings, gated residual blocks and causal attention. It estimates three quantiles at every horizon step. The reported error uses the final step.
* The gradient boosting interval uses a separate purged calibration segment. The reported coverage is empirical. Overlapping financial returns can violate exchangeability.
* The ensemble adapts to filtered regimes. It updates errors after the previous return horizon has elapsed. The zero-return and equal-weight comparisons measure incremental value.
* Chronos-2 runs on at most 12 held-out origins, each capped at 512 closes. Synthetic regular time coordinates encode session order. The reported 80% interval and median absolute error are measured on returns. No calendar information or future covariates are supplied.

## Local Chronos-2 setup

The [Amazon model card](https://huggingface.co/amazon/chronos-2) describes the checkpoint and prediction interface. The local snapshot uses revision `915ec4364a8c2ad819c5cbfaf17fb092943969b0` with config.json and model.safetensors. The expected SHA-256 for the weights is `ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42`.

Use PowerShell in backend. The temporary test cache is ignored by Git. Keep the overlay before the library path for compatible tokenizer and hub versions. Prepend these paths to the process that serves the benchmark. No global Python package configuration is needed.

```powershell
$env:PYTHONPATH = ".pytest_cache/chronos/overlay;.pytest_cache/chronos/lib;$env:PYTHONPATH"
$env:HF_HOME = ".pytest_cache/chronos/hf"
$env:HF_HUB_OFFLINE = "1"
$env:BMA_CHRONOS2_PATH = ".pytest_cache/chronos/weights"
$env:OMP_NUM_THREADS = "2"
python -c "import numpy as np; from app.ml.temporal_research import chronos_forecasts; print(chronos_forecasts(np.arange(100.,200.), np.array([96]), 2))"
```

This deterministic ramp is an isolated interface test. It cannot measure real market performance.

The actual offline run loaded all 170 tensors from the checksum-verified file and produced finite ordered quantiles. The complete local cache used 662,637,982 bytes. This used Chronos Forecasting 3.0.0, Transformers 5.27.1, Tokenizers 0.23.3 and Hugging Face Hub 2.8.0. No global package was changed.

For a fresh isolated environment, install `python -m pip install -r requirements-temporal.txt` and supply the two snapshot files in the weights directory. Omit the PYTHONPATH overlay when using that environment. Clearing the local pytest cache deletes the cached model and overlays.
