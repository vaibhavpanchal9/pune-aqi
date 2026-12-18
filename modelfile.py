"""The model file: where it is, how to read it, and its tiers.

One place for the path, so forecast.py (which writes forecasts) and service.py (which serves them)
cannot point at different models. No pandas and no numpy here: the API imports this module.

A model file is JSON. Version 1 (models/v1.json) is one ridge model. From version 2 a file holds
several "tiers" of the same recipe, richest first; forecast.py uses the first tier whose features
are all present for an hour. tiers_of() reads both layouts.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = "models/v2.json"
LIVE = "models/live.json"       # which models run every hour, and which one serves each station

_TIER_KEYS = ("features", "mean", "scale", "coef", "intercept", "band", "trained_on")


def _here(path):
    p = Path(path)
    if not p.is_absolute() and not p.exists():       # run from another directory: look next to this file
        p = ROOT / path
    return p


def load_model(path=DEFAULT_MODEL):
    return json.loads(_here(path).read_text())


def live_models(path=LIVE):
    """{"serve": {sensor_id: model file}, "run": [model files]} from models/live.json (docs/decisions.md,
    2026-12-18 (15)). "run" is every served model, then every one in "also_run", such as Pashan's v2 while
    rule L runs. Refused: a file served for a station it was not fitted for, and two models that would write
    under the same station and version, where the second's forecasts would be dropped without a word."""
    listed = json.loads(_here(path).read_text())
    serve = {int(sensor): file for sensor, file in listed["serve"].items()}
    run = list(serve.values()) + [file for file in listed.get("also_run", []) if file not in serve.values()]
    for sensor, file in serve.items():
        if load_model(file)["sensor_id"] != sensor:
            raise ValueError(f"{file} is not a model for sensor {sensor}")
    keys = [(load_model(file)["sensor_id"], load_model(file)["version"]) for file in run]
    if len(set(keys)) != len(keys):
        raise ValueError(f"two models would write under the same station and version: {keys}")
    return {"serve": serve, "run": run}


def tiers_of(spec):
    """The model's tiers, richest first. A v1 file (no "tiers" key) is a single tier called 'full'."""
    if "tiers" in spec:
        return spec["tiers"]
    tier = {"name": "full", **{k: spec[k] for k in _TIER_KEYS if k in spec}}
    tier["walk_forward"] = spec.get("walk_forward")
    return [tier]
