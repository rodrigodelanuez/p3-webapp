import sys
from pathlib import Path

from server.base import Prediction, PropertyPredictor

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_model_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


class PeriodicTDLPredictor(PropertyPredictor):
    def load(self) -> None:
        params = self.config["params"]
        code_dir = resolve_model_path(params["code_dir"])
        if not code_dir.is_dir():
            raise FileNotFoundError(f"periodic-tdl code dir not found: {code_dir}")

        if str(code_dir) not in sys.path:
            sys.path.insert(0, str(code_dir))
        from predict_single_polymer import predict_tg

        self._predict_tg = predict_tg
        self.deploy_dir = resolve_model_path(params["deploy_dir"])
        self.splits = params["splits"]

    def predict(self, smiles: list[str]) -> list[list[Prediction]]:
        prop = self.config["properties"][0]
        predictions = []

        for value in smiles:
            result = self._predict_tg(
                value, deploy_dir=self.deploy_dir, splits=self.splits
            )
            predictions.append(
                [
                    Prediction(
                        property=prop["name"],
                        value=result["Tg_pred"],
                        unit=prop["unit"],
                        uncertainty=result["Tg_std"] or None,
                        model_id=self.model_id,
                    )
                ]
            )

        return predictions
