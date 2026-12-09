import importlib
import threading
from pathlib import Path

import yaml

from server.base import PropertyPredictor


class ModelRegistry:
    def __init__(self, config_dir: Path):
        self._configs: dict[str, dict] = {}
        self._loaded: dict[str, PropertyPredictor] = {}
        self._load_lock = threading.Lock()

        for path in sorted(config_dir.glob("*.yaml")):
            config = yaml.safe_load(path.read_text())
            if not config:
                continue
            if not isinstance(config, dict):
                raise ValueError(f"model config must be a mapping: {path}")
            if not config.get("enabled", True):
                continue

            missing = {"id", "name", "adapter", "properties"} - config.keys()
            if missing:
                raise ValueError(
                    f"model config {path} is missing: {', '.join(sorted(missing))}"
                )
            model_id = config["id"]
            if model_id in self._configs:
                raise ValueError(f"duplicate model id {model_id!r}: {path}")
            self._configs[model_id] = config

    def list_models(self) -> list[dict]:
        return [
            {
                "id": cfg["id"],
                "name": cfg["name"],
                "display_name": cfg.get("display_name", cfg["name"]),
                "description": cfg.get("description", ""),
                "properties": cfg["properties"],
            }
            for cfg in self._configs.values()
        ]

    def has(self, model_id: str) -> bool:
        return model_id in self._configs

    def property_names(self, model_id: str) -> set[str]:
        return {prop["name"] for prop in self._configs[model_id]["properties"]}

    def get(self, model_id: str) -> PropertyPredictor:
        if model_id in self._loaded:
            return self._loaded[model_id]

        with self._load_lock:
            if model_id in self._loaded:
                return self._loaded[model_id]

            if model_id not in self._configs:
                raise KeyError(f"Unknown model id: {model_id!r}")

            cfg = self._configs[model_id]
            module_path, class_name = cfg["adapter"].split(":")
            adapter_cls = getattr(importlib.import_module(module_path), class_name)

            predictor = adapter_cls(cfg)
            predictor.load()
            self._loaded[model_id] = predictor
            return predictor
