"""Load the labelled French tax evaluation set."""

from __future__ import annotations

import json
from pathlib import Path

from rag.evaluation.models import EvalExample

DEFAULT_DATASET = Path(__file__).parent / "datasets" / "fr_tax_eval.json"


def load_eval_set(path: Path | str | None = None) -> list[EvalExample]:
    """Parse the JSON eval set into validated `EvalExample`s."""
    p = Path(path) if path is not None else DEFAULT_DATASET
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [EvalExample.model_validate(item) for item in raw]
