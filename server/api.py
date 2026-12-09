import logging
import os
import threading
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server.base import Prediction
from server.history import PredictionHistory, PredictionKeyLocks
from server.registry import ModelRegistry
from server.validation import InvalidSMILESError, validate_smiles

CONFIG_DIR = Path(__file__).resolve().parent.parent / "configs"
DEFAULT_HISTORY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "prediction_history.csv"
)
HISTORY_PATH = Path(os.environ.get("P3_WEBAPP_HISTORY_CSV", DEFAULT_HISTORY_PATH))
MAX_CONCURRENT_INFERENCES = 10

logger = logging.getLogger(__name__)
app = FastAPI(title="p3-webapp")


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
registry = ModelRegistry(CONFIG_DIR)
history = PredictionHistory(HISTORY_PATH)
inference_slots = threading.BoundedSemaphore(MAX_CONCURRENT_INFERENCES)
prediction_key_locks = PredictionKeyLocks()


class PredictRequest(BaseModel):
    smiles: list[str]
    model_ids: list[str]


class PredictionOut(BaseModel):
    property: str
    value: float
    unit: str
    uncertainty: float | None = None
    model_id: str


class MoleculeResult(BaseModel):
    smiles: str
    predictions: list[PredictionOut]
    error: str | None = None


class PredictResponse(BaseModel):
    results: list[MoleculeResult]


class HistoryEntry(PredictionOut):
    created_at: str
    smiles: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/models")
def list_models():
    return registry.list_models()


@app.get("/history", response_model=list[HistoryEntry])
def list_history(limit: int = Query(default=100, ge=1, le=1000)):
    return history.list_rows(limit)


@app.get("/validate")
def validate(smiles: str):
    try:
        validate_smiles(smiles)
        return {"valid": True}
    except InvalidSMILESError as e:
        return {"valid": False, "error": str(e)}


def _predict_with_cache(
    model_id: str,
    smiles_list: list[str],
) -> list[list[Prediction]]:
    expected_properties = registry.property_names(model_id)
    predictions_by_smiles: dict[str, list[Prediction]] = {}
    unique_smiles = list(dict.fromkeys(smiles_list))

    with prediction_key_locks.hold({(smiles, model_id) for smiles in unique_smiles}):
        uncached_smiles: list[str] = []
        for smiles in unique_smiles:
            cached = history.get(smiles, model_id, expected_properties)
            if cached is None:
                uncached_smiles.append(smiles)
            else:
                predictions_by_smiles[smiles] = cached

        if uncached_smiles:
            with inference_slots:
                predictor = registry.get(model_id)
                fresh_predictions = predictor.predict(uncached_smiles)
            history.record_many(zip(uncached_smiles, fresh_predictions, strict=True))
            predictions_by_smiles.update(
                zip(uncached_smiles, fresh_predictions, strict=True)
            )

    return [predictions_by_smiles[smiles] for smiles in smiles_list]


def validate_inputs(smiles_list):
    valid_indices = []
    valid_smiles = []
    errors = {}

    for index, smiles in enumerate(smiles_list):
        try:
            validate_smiles(smiles)
            valid_indices.append(index)
            valid_smiles.append(smiles.strip())
        except InvalidSMILESError as exc:
            errors[index] = str(exc)

    return valid_indices, valid_smiles, errors


def predict_models(model_ids, valid_smiles):
    predictions = {}
    errors = {}

    for model_id in model_ids:
        if not registry.has(model_id):
            errors[model_id] = f"unknown model id: {model_id!r}"
            continue
        if not valid_smiles:
            predictions[model_id] = []
            continue

        try:
            predictions[model_id] = _predict_with_cache(model_id, valid_smiles)
        except Exception:
            logger.exception("prediction failed for model %s", model_id)
            errors[model_id] = f"prediction failed for model {model_id!r}"

    return predictions, errors


def molecule_result(smiles, position, model_ids, predictions, errors):
    values = []
    messages = []

    for model_id in model_ids:
        if model_id in errors:
            messages.append(errors[model_id])
            continue

        values.extend(
            PredictionOut(**asdict(prediction))
            for prediction in predictions[model_id][position]
        )

    return MoleculeResult(
        smiles=smiles,
        predictions=values,
        error="; ".join(messages) or None,
    )


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest):
    indices, smiles, validation_errors = validate_inputs(request.smiles)
    predictions, model_errors = predict_models(request.model_ids, smiles)
    results = [None] * len(request.smiles)

    for position, index in enumerate(indices):
        results[index] = molecule_result(
            request.smiles[index],
            position,
            request.model_ids,
            predictions,
            model_errors,
        )

    for index, error in validation_errors.items():
        results[index] = MoleculeResult(
            smiles=request.smiles[index],
            predictions=[],
            error=error,
        )

    return PredictResponse(results=results)


WEBAPP_DIST = Path(__file__).resolve().parent.parent / "app" / "dist"
if WEBAPP_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEBAPP_DIST, html=True), name="app")
