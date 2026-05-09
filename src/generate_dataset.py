"""
Synthetic inpatient stays → SQLite loader (Patient Readmission Analytics)

Step 1: We invent plausible hospital episodes (demographics + clinical labels only).
Step 2: Length of stay and a 30-day readmission flag are derived so charts look realistic.
Step 3: Everything is written to SQLite for SQL practice — no real PHI is used anywhere.

Run from the project root:

    python -m src.generate_dataset
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

# Project root sits one directory above this `src/` package.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

# SQLite file written on disk (ignored by git — see `.gitignore`).
DEFAULT_DB_PATH = DATA_DIR / "readmission_analytics.db"

# --- Pools for categorical fields (education/demo only — not mapped to real patients) ---

DEPARTMENTS = [
    "Cardiology",
    "General Medicine",
    "Pulmonology",
    "Nephrology",
    "Endocrine",
    "Gastroenterology",
    "Neurology",
    "Oncology",
]

GENDERS = ["Female", "Male", "Other / Unspecified"]

# Diagnoses with a latent “readmission pressure” score used only to bias the Yes/No flag.
DIAGNOSIS_PROFILES = [
    ("Heart failure exacerbation", 0.26),
    ("COPD exacerbation", 0.24),
    ("Pneumonia", 0.20),
    ("Acute kidney injury", 0.18),
    ("Sepsis (resolved)", 0.21),
    ("Unstable angina / NSTEMI", 0.15),
    ("Diabetes-related complications", 0.17),
    ("Stroke / TIA", 0.12),
    ("GI bleed (stable)", 0.13),
    ("Electrolyte disorder", 0.11),
]


def _draw_diagnosis_column(rng: np.random.Generator, size: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Pick a diagnosis for every row AND return each diagnosis's readmission weight.

    Separate arrays keep the dataframe tidy while preserving the probabilistic link
    between label and downstream readmission likelihood.
    """
    labels = np.array([pair[0] for pair in DIAGNOSIS_PROFILES], dtype=object)
    weights = np.array([pair[1] for pair in DIAGNOSIS_PROFILES], dtype=float)
    choice_idx = rng.choice(np.arange(len(labels)), size=size, p=weights / weights.sum())
    diag_names = labels[choice_idx]
    diag_weights = np.array([DIAGNOSIS_PROFILES[i][1] for i in choice_idx], dtype=float)
    return diag_names, diag_weights


def generate_patient_admissions(
    *,
    num_rows: int = 3800,
    random_seed: int = 42,
    start_day: str = "2025-07-01",
    span_days: int = 365,
) -> pd.DataFrame:
    """
    Build a synthetic dataframe with one row per hospital stay (episode).

    How the readmission flag is simulated (portfolio intuition only):

    - Some diagnoses historically show higher 30-day return rates; we exaggerate lightly
      so dashboards show contrast between departments/diagnoses.

    - Longer lengths of stay nudge probability down or up randomly — real processes are
      messier — but it keeps exploratory charts from looking perfectly uniform.
    """
    rng = np.random.default_rng(random_seed)

    # Synthetic patients: recycle a subset so DISTINCT counts differ from episode counts.
    unique_patients_target = max(1, int(num_rows * 0.82))
    patient_pool = np.array([f"P-{idx + 1:05d}" for idx in range(unique_patients_target)])
    patient_id = rng.choice(patient_pool, size=num_rows, replace=True)

    age = rng.integers(22, 95, size=num_rows)
    gender = rng.choice(np.array(GENDERS), size=num_rows, p=[0.53, 0.45, 0.02])
    department = rng.choice(
        np.array(DEPARTMENTS),
        size=num_rows,
        p=np.array([0.15, 0.22, 0.13, 0.10, 0.09, 0.10, 0.11, 0.10]),
    )

    diagnosis, diag_pressure = _draw_diagnosis_column(rng, num_rows)

    admission_offset = rng.integers(0, span_days, size=num_rows)
    admission_date = pd.to_datetime(start_day) + pd.to_timedelta(admission_offset.astype(int), unit="D")

    # LOS in whole days — diagnosis-weighted anchors with noise (floor at 1 day).
    los_anchor = rng.choice(np.array([2, 4, 6, 8, 10, 13], dtype=float), size=num_rows, p=[0.2, 0.23, 0.2, 0.17, 0.12, 0.08])
    los_pressure = diag_pressure * 44.0
    raw_los = np.clip(np.round(rng.normal(loc=los_anchor + 0.12 * los_pressure, scale=3.8)), 1, 45)
    length_of_stay = raw_los.astype(int)

    discharge_date = admission_date + pd.to_timedelta(length_of_stay, unit="D")

    # Logistic blend: diagnosis pressure + LOS tempering + departmental noise + randomness.
    logit = (
        -1.95
        + 3.1 * diag_pressure
        + 0.012 * np.clip(110 - age, -10, 30) / 15.0
        - 0.018 * np.clip(length_of_stay.astype(float), 1.0, 40.0)
        + rng.normal(0.0, 0.42, size=num_rows)
    )
    dept_factor = rng.normal(0.0, 0.18, size=num_rows)
    readmit_probability = 1.0 / (1.0 + np.exp(-(logit + dept_factor)))

    yes_mask = rng.random(size=num_rows) < readmit_probability
    readmitted_within_30_days = np.where(yes_mask, "Yes", "No")

    frame = pd.DataFrame(
        {
            "patient_id": patient_id,
            "age": age.astype(int),
            "gender": gender,
            "department": department,
            "diagnosis": diagnosis,
            "admission_date": admission_date,
            "discharge_date": discharge_date,
            "readmitted_within_30_days": readmitted_within_30_days,
            "length_of_stay": length_of_stay,
        }
    ).sort_values(["discharge_date", "patient_id"], ignore_index=True)

    return frame


def persist_to_sqlite(df: pd.DataFrame, *, db_path: Path) -> None:
    """Step 4: Materialize SQLite schema + INSERT rows (fresh build every run)."""

    db_path.parent.mkdir(parents=True, exist_ok=True)

    ddl = """
    DROP TABLE IF EXISTS patient_admissions;
    CREATE TABLE patient_admissions (
        patient_id                TEXT NOT NULL,
        age                       INTEGER NOT NULL CHECK (age BETWEEN 18 AND 120),
        gender                    TEXT NOT NULL,
        department                TEXT NOT NULL,
        diagnosis                 TEXT NOT NULL,
        admission_date            TEXT NOT NULL,
        discharge_date            TEXT NOT NULL,
        readmitted_within_30_days TEXT NOT NULL CHECK (readmitted_within_30_days IN ('Yes', 'No')),
        length_of_stay            INTEGER NOT NULL CHECK (length_of_stay > 0)
    );

    CREATE INDEX idx_patients_dept ON patient_admissions (department);
    CREATE INDEX idx_patients_readmit ON patient_admissions (readmitted_within_30_days);
    CREATE INDEX idx_patients_diag ON patient_admissions (diagnosis);
    """

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(ddl)
        uploads = df.copy()
        uploads["admission_date"] = uploads["admission_date"].dt.strftime("%Y-%m-%d")
        uploads["discharge_date"] = uploads["discharge_date"].dt.strftime("%Y-%m-%d")
        uploads.to_sql("patient_admissions", conn, if_exists="append", index=False)
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic inpatient readmission demo data → SQLite.",
    )
    parser.add_argument("--rows", type=int, default=3800, help="Number of inpatient stays.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="SQLite database destination.",
    )
    args = parser.parse_args()

    cohort = generate_patient_admissions(num_rows=args.rows, random_seed=args.seed)
    persist_to_sqlite(cohort, db_path=args.output)
    print(f"Wrote {len(cohort):,} stays covering {cohort['patient_id'].nunique():,} patients → {args.output}")


if __name__ == "__main__":
    main()
