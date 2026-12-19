"""Shared interfaces for nanopipe stages."""

import os as _os
import sys as _sys

if _os.name == "nt":
    # Windows writes redirected stdout/stderr in the legacy code page; model output and logs are UTF-8.
    for _stream in (_sys.stdout, _sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

# Set library switches before importing the Hub, including nanochat's optional
# CUDA kernel loader. Missing kernels fall back to native torch attention.
if _os.environ.get("NANOPIPE_OFFLINE") == "1":
    _os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                       TRANSFORMERS_OFFLINE="1", UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never")
