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
