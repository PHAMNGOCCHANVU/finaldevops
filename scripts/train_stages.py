"""Train and evaluate the 3-stage Random Forest early warning models.

Usage:
    python scripts/train_stages.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import (
    RepeatedStratifiedKFold,
    RandomizedSearchCV,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.features import (
    CLASS_LABELS,
    STAGE_FEATURES,
    build_feature_matrix,
    classify_performance,
    get_stage_column_indices,
)

RANDOM_STATE = 42
DATA_PATH = ROOT_DIR / "data" / "student" / "student-mat.csv"
OUTPUT_DIR = ROOT_DIR / "app" / "models"


def load_dataset(path: Path) -> tuple[list[dict], list[float], list[float], np.ndarray]:
    """Read student-mat.csv and extract raw profiles, G1, G2, and target labels."""
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found at {path}")

    profiles: list[dict] = []
    g1_values: list[float] = []
    g2_values: list[float] = []
    labels: list[str] = []

    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            profiles.append(row)
            g1_values.append(float(row["G1"]))
            g2_values.append(float(row["G2"]))
            labels.append(classify_performance(float(row["G3"])))

    return profiles, g1_values, g2_values, np.array(labels)


def build_stage_pipeline(stage: str) -> Pipeline:
    """Create the preprocessing + feature selection + RandomForest pipeline for a stage."""
    cat_indices, num_indices = get_stage_column_indices(stage)
    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", drop="if_binary"),
                cat_indices,
            ),
            (
                "numerical",
                StandardScaler(),
                num_indices,
            ),
        ]
    )
    classifier = RandomForestClassifier(
        class_weight="balanced",
        bootstrap=True,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    return Pipeline(
        [
            ("preprocessor", preprocessor),
            ("selector", SelectKBest(score_func=f_classif)),
            ("classifier", classifier),
        ]
    )


def train_single_stage(
    stage: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
) -> tuple[Pipeline, dict]:
    """Run RandomizedSearchCV with RepeatedStratifiedKFold and evaluate on hold-out test set."""
    pipeline = build_stage_pipeline(stage)
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=RANDOM_STATE)

    param_grid = {
        "selector__k": [12, 18, 24, "all"],
        "classifier__n_estimators": [150, 250],
        "classifier__max_depth": [3, 4, 5, 6],
        "classifier__min_samples_split": [8, 12, 16],
        "classifier__min_samples_leaf": [5, 8, 10, 15],
        "classifier__max_features": ["sqrt", 0.5],
        "classifier__max_samples": [0.7, 0.85],
        "classifier__ccp_alpha": [0.0, 0.002, 0.005],
    }

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=param_grid,
        n_iter=25,
        cv=cv,
        scoring="f1_macro",
        return_train_score=True,
        random_state=RANDOM_STATE,
        n_jobs=-1,
        refit=True,
    )
    search.fit(X_train, y_train)

    best_model: Pipeline = search.best_estimator_
    best_idx = search.best_index_
    cv_train_f1 = float(search.cv_results_["mean_train_score"][best_idx])
    cv_val_f1 = float(search.best_score_)
    cv_gap = cv_train_f1 - cv_val_f1

    y_pred = best_model.predict(X_test)
    test_acc = float(accuracy_score(y_test, y_pred))
    test_f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))
    test_precision = float(
        precision_score(y_test, y_pred, average="macro", zero_division=0)
    )
    test_recall = float(
        recall_score(y_test, y_pred, average="macro", zero_division=0)
    )

    metrics = {
        "stage": stage,
        "artifact": f"model_{stage}.joblib",
        "feature_count": len(STAGE_FEATURES[stage]),
        "features": STAGE_FEATURES[stage],
        "cv_train_f1": round(cv_train_f1, 4),
        "cv_val_f1": round(cv_val_f1, 4),
        "cv_gap": round(cv_gap, 4),
        "test_accuracy": round(test_acc, 4),
        "test_f1_macro": round(test_f1, 4),
        "test_precision_macro": round(test_precision, 4),
        "test_recall_macro": round(test_recall, 4),
        "best_params": {k: v for k, v in search.best_params_.items()},
    }
    return best_model, metrics


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    profiles, g1_values, g2_values, y = load_dataset(DATA_PATH)

    indices = np.arange(len(y))
    train_idx, test_idx = train_test_split(
        indices,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=y,
    )
    y_train, y_test = y[train_idx], y[test_idx]

    print(
        f"Dataset loaded: {len(y)} samples | Train={len(train_idx)} | Test={len(test_idx)}"
    )

    stage_metrics: dict[str, dict] = {}
    for stage in ("stage1", "stage2", "stage3"):
        X_all = build_feature_matrix(profiles, stage, g1_values, g2_values)
        X_train, X_test = X_all[train_idx], X_all[test_idx]
        model, metrics = train_single_stage(stage, X_train, y_train, X_test, y_test)

        artifact_path = OUTPUT_DIR / f"model_{stage}.joblib"
        joblib.dump(model, artifact_path)
        stage_metrics[stage] = metrics

        print(
            f"[{stage}] "
            f"CV Train F1={metrics['cv_train_f1']:.4f} | "
            f"CV Val F1={metrics['cv_val_f1']:.4f} | "
            f"CV Gap={metrics['cv_gap']:.4f} | "
            f"Test Acc={metrics['test_accuracy']:.4f} | "
            f"Test Macro F1={metrics['test_f1_macro']:.4f}"
        )

    f1_s1 = stage_metrics["stage1"]["test_f1_macro"]
    f1_s2 = stage_metrics["stage2"]["test_f1_macro"]
    f1_s3 = stage_metrics["stage3"]["test_f1_macro"]
    quality_gate_passed = f1_s3 > f1_s2 > f1_s1

    metadata = {
        "model_version": "v2-multistage",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "data/student/student-mat.csv",
        "total_samples": int(len(y)),
        "train_samples": int(len(train_idx)),
        "test_samples": int(len(test_idx)),
        "class_labels": CLASS_LABELS,
        "quality_gate": {
            "rule": "test_f1_macro(stage3) > test_f1_macro(stage2) > test_f1_macro(stage1)",
            "passed": quality_gate_passed,
            "stage1_f1": f1_s1,
            "stage2_f1": f1_s2,
            "stage3_f1": f1_s3,
        },
        "stages": stage_metrics,
    }

    metadata_path = OUTPUT_DIR / "model_metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(
        f"\nQuality Gate ({metadata['quality_gate']['rule']}): "
        f"{'PASSED' if quality_gate_passed else 'FAILED'} "
        f"({f1_s3:.4f} > {f1_s2:.4f} > {f1_s1:.4f})"
    )

    return 0 if quality_gate_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
