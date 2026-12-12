"""Shared feature schema, defaults, and deterministic feature engineering."""

from __future__ import annotations

from typing import Any
import numpy as np

CATEGORICAL_FEATURES: list[str] = [
    "school",
    "sex",
    "address",
    "famsize",
    "Pstatus",
    "Mjob",
    "Fjob",
    "reason",
    "guardian",
    "schoolsup",
    "famsup",
    "paid",
    "activities",
    "nursery",
    "higher",
    "internet",
    "romantic",
]

RAW_NUMERICAL_FEATURES: list[str] = [
    "age",
    "Medu",
    "Fedu",
    "traveltime",
    "studytime",
    "failures",
    "famrel",
    "freetime",
    "goout",
    "Dalc",
    "Walc",
    "health",
    "absences",
]

ENGINEERED_FEATURES: list[str] = [
    "total_support",
    "total_alcohol",
    "parent_education",
]

BASE_FEATURES: list[str] = (
    CATEGORICAL_FEATURES + RAW_NUMERICAL_FEATURES + ENGINEERED_FEATURES
)

STAGE_FEATURES: dict[str, list[str]] = {
    "stage1": BASE_FEATURES,
    "stage2": BASE_FEATURES + ["G1"],
    "stage3": BASE_FEATURES + ["G1", "G2"],
}

CLASS_LABELS: list[str] = ["Gioi", "Kha", "Trung_binh", "Yeu"]

CLASS_DISPLAY_NAMES: dict[str, str] = {
    "Gioi": "Giỏi",
    "Kha": "Khá",
    "Trung_binh": "Trung bình",
    "Yeu": "Yếu",
}

# Modal (categorical) and median (numerical) baseline values from data/student/student-mat.csv
DEFAULT_BASE_PROFILE: dict[str, Any] = {
    "school": "GP",
    "sex": "F",
    "address": "U",
    "famsize": "GT3",
    "Pstatus": "T",
    "Mjob": "other",
    "Fjob": "other",
    "reason": "course",
    "guardian": "mother",
    "schoolsup": "no",
    "famsup": "yes",
    "paid": "no",
    "activities": "yes",
    "nursery": "yes",
    "higher": "yes",
    "internet": "yes",
    "romantic": "no",
    "age": 17,
    "Medu": 3,
    "Fedu": 2,
    "traveltime": 1,
    "studytime": 2,
    "failures": 0,
    "famrel": 4,
    "freetime": 3,
    "goout": 3,
    "Dalc": 1,
    "Walc": 2,
    "health": 4,
    "absences": 4,
}


def classify_performance(score: float) -> str:
    """Map numeric G3 score (0-20) to one of 4 performance labels."""
    if score >= 16:
        return "Gioi"
    if score >= 13:
        return "Kha"
    if score >= 10:
        return "Trung_binh"
    return "Yeu"


def enrich_features(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge defaults for missing base keys and compute engineered features."""
    enriched: dict[str, Any] = dict(DEFAULT_BASE_PROFILE)
    for key, val in raw.items():
        if val is not None and key in DEFAULT_BASE_PROFILE:
            if key in CATEGORICAL_FEATURES:
                enriched[key] = str(val)
            else:
                enriched[key] = float(val)

    enriched["total_support"] = int(enriched["schoolsup"] == "yes") + int(
        enriched["famsup"] == "yes"
    )
    enriched["total_alcohol"] = float(enriched["Dalc"]) + float(enriched["Walc"])
    enriched["parent_education"] = (
        float(enriched["Medu"]) + float(enriched["Fedu"])
    ) / 2.0
    return enriched


def build_feature_row(
    profile: dict[str, Any],
    stage: str,
    g1: float | None = None,
    g2: float | None = None,
) -> np.ndarray:
    """Build a (1, n_features) dtype=object numpy array in exact stage column order."""
    if stage not in STAGE_FEATURES:
        raise ValueError(f"Unsupported stage: {stage}")
    if stage in ("stage2", "stage3") and g1 is None:
        raise ValueError(f"Stage {stage} requires g1")
    if stage == "stage3" and g2 is None:
        raise ValueError("Stage stage3 requires g2")

    enriched = enrich_features(profile)
    if g1 is not None:
        enriched["G1"] = float(g1)
    if g2 is not None:
        enriched["G2"] = float(g2)

    cols = STAGE_FEATURES[stage]
    row = [enriched[col] for col in cols]
    return np.array([row], dtype=object)


def build_feature_matrix(
    profiles: list[dict[str, Any]],
    stage: str,
    g1_values: list[float] | None = None,
    g2_values: list[float] | None = None,
) -> np.ndarray:
    """Build a (n_samples, n_features) dtype=object array for batch training/evaluation."""
    if stage not in STAGE_FEATURES:
        raise ValueError(f"Unsupported stage: {stage}")

    cols = STAGE_FEATURES[stage]
    rows: list[list[Any]] = []
    for idx, profile in enumerate(profiles):
        enriched = enrich_features(profile)
        if stage in ("stage2", "stage3"):
            if g1_values is None:
                raise ValueError(f"Stage {stage} requires g1_values")
            enriched["G1"] = float(g1_values[idx])
        if stage == "stage3":
            if g2_values is None:
                raise ValueError("Stage stage3 requires g2_values")
            enriched["G2"] = float(g2_values[idx])
        rows.append([enriched[col] for col in cols])

    return np.array(rows, dtype=object)


def get_stage_column_indices(stage: str) -> tuple[list[int], list[int]]:
    """Return (categorical_indices, numerical_indices) for ColumnTransformer."""
    cols = STAGE_FEATURES[stage]
    cat_set = set(CATEGORICAL_FEATURES)
    cat_indices = [i for i, c in enumerate(cols) if c in cat_set]
    num_indices = [i for i, c in enumerate(cols) if c not in cat_set]
    return cat_indices, num_indices
