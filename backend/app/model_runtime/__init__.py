"""Bundled model runtime and model management.

Rika can run in two modes. ``external`` expects the operator to start
``llama-server`` (the original contract). ``managed`` makes the application own
the binaries, the model files and the two server processes, so a user only has
to pick a model in the UI.
"""

from __future__ import annotations

from app.model_runtime.catalog import Catalog, ModelEntry, RuntimePack, load_catalog
from app.model_runtime.hardware import HardwareProfile, FitInfo, probe_hardware

__all__ = [
    "Catalog",
    "FitInfo",
    "HardwareProfile",
    "ModelEntry",
    "RuntimePack",
    "load_catalog",
    "probe_hardware",
]
