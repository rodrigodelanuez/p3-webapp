from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Prediction:
    property: str
    value: float
    unit: str
    uncertainty: float | None = None
    model_id: str = ""


class PropertyPredictor(ABC):
    def __init__(self, config: dict):
        self.config = config
        self.model_id = config["id"]

    @abstractmethod
    def load(self) -> None: ...

    @abstractmethod
    def predict(self, smiles: list[str]) -> list[list[Prediction]]: ...
