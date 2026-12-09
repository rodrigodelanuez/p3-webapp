import csv
import os
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from server.base import Prediction

CSV_FIELDS = (
    "created_at",
    "smiles",
    "model_id",
    "property",
    "value",
    "unit",
    "uncertainty",
)


class PredictionHistory:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._rows: list[dict[str, str]] = []
        self._index: dict[tuple[str, str], dict[str, dict[str, str]]] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.path.exists():
                return
            with self.path.open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames != list(CSV_FIELDS):
                    raise ValueError(
                        f"unexpected columns in prediction history {self.path}: "
                        f"{reader.fieldnames!r}"
                    )
                for row in reader:
                    self._add_to_memory(row)

    def _add_to_memory(self, row: dict[str, str]) -> None:
        clean_row = {field: row.get(field, "") for field in CSV_FIELDS}
        self._rows.append(clean_row)
        key = (clean_row["smiles"], clean_row["model_id"])
        self._index.setdefault(key, {})[clean_row["property"]] = clean_row

    def get(
        self,
        smiles: str,
        model_id: str,
        expected_properties: set[str],
    ) -> list[Prediction] | None:
        with self._lock:
            rows_by_property = self._index.get((smiles, model_id))
            if rows_by_property is None or set(rows_by_property) != expected_properties:
                return None

            return [
                Prediction(
                    property=row["property"],
                    value=float(row["value"]),
                    unit=row["unit"],
                    uncertainty=(
                        float(row["uncertainty"]) if row["uncertainty"] else None
                    ),
                    model_id=row["model_id"],
                )
                for row in rows_by_property.values()
            ]

    def record_many(
        self,
        results: Iterable[tuple[str, list[Prediction]]],
    ) -> None:
        result_list = [
            (smiles, predictions) for smiles, predictions in results if predictions
        ]
        if not result_list:
            return

        created_at = datetime.now(UTC).isoformat()
        new_rows: list[dict[str, str]] = []
        replaced_keys: set[tuple[str, str]] = set()
        for smiles, predictions in result_list:
            model_ids = {prediction.model_id for prediction in predictions}
            if len(model_ids) != 1:
                raise ValueError(
                    "all predictions for one structure must use one model_id"
                )
            model_id = next(iter(model_ids))
            replaced_keys.add((smiles, model_id))

            new_rows.extend(
                {
                    "created_at": created_at,
                    "smiles": smiles,
                    "model_id": model_id,
                    "property": prediction.property,
                    "value": repr(float(prediction.value)),
                    "unit": prediction.unit,
                    "uncertainty": (
                        ""
                        if prediction.uncertainty is None
                        else repr(float(prediction.uncertainty))
                    ),
                }
                for prediction in predictions
            )

        with self._lock:
            next_rows = [
                row
                for row in self._rows
                if (row["smiles"], row["model_id"]) not in replaced_keys
            ]
            next_rows.extend(new_rows)

            self._write_atomically(next_rows)
            self._rows = []
            self._index = {}
            for row in next_rows:
                self._add_to_memory(row)

    def list_rows(self, limit: int = 100) -> list[dict[str, str | float | None]]:
        with self._lock:
            rows = self._rows[-limit:]
            return [
                {
                    "created_at": row["created_at"],
                    "smiles": row["smiles"],
                    "model_id": row["model_id"],
                    "property": row["property"],
                    "value": float(row["value"]),
                    "unit": row["unit"],
                    "uncertainty": (
                        float(row["uncertainty"]) if row["uncertainty"] else None
                    ),
                }
                for row in reversed(rows)
            ]

    def _write_atomically(self, rows: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        try:
            with temporary_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
        finally:
            temporary_path.unlink(missing_ok=True)


class PredictionKeyLocks:
    def __init__(self):
        self._guard = threading.Lock()
        self._locks: dict[tuple[str, str], tuple[threading.Lock, int]] = {}

    @contextmanager
    def hold(
        self,
        keys: set[tuple[str, str]],
    ) -> Iterator[None]:
        with self._guard:
            acquired = []
            for key in sorted(keys):
                lock, references = self._locks.get(key, (threading.Lock(), 0))
                self._locks[key] = (lock, references + 1)
                acquired.append((key, lock))

        for _, lock in acquired:
            lock.acquire()

        try:
            yield
        finally:
            for key, lock in reversed(acquired):
                lock.release()
                with self._guard:
                    current_lock, references = self._locks[key]
                    if references == 1:
                        del self._locks[key]
                    else:
                        self._locks[key] = (current_lock, references - 1)
