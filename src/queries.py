"""
Reusable SQL strings for Patient Readmission Analytics.

Step A: Paste-friendly queries also live under `sql/analytics_queries.sql` for mentors/recruiters.
Step B: `pandas.read_sql_query` consumes the same snippets inside Python (see appendix in app.py).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

FULL_TABLE_SQL = """
SELECT patient_id,
       age,
       gender,
       department,
       diagnosis,
       admission_date,
       discharge_date,
       readmitted_within_30_days,
       length_of_stay
FROM patient_admissions;
"""

# Requirement: total distinct patients touching the analytic warehouse.
TOTAL_PATIENTS_SQL = """
SELECT COUNT(DISTINCT patient_id) AS total_patients,
       COUNT(*)                AS total_stays
FROM patient_admissions;
"""

# Requirement: cohort-level readmission rate (30-day indicator == 'Yes').
READMISSION_PERCENTAGE_SQL = """
SELECT ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           ) AS readmission_percentage
FROM patient_admissions;
"""

# Requirement: departmental concentration of Yes flags.
DEPARTMENT_READMISSION_COUNTS_SQL = """
SELECT department,
       SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END) AS readmitted_stays,
       COUNT(*)                                                           AS stays,
       ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           )                                                               AS pct_readmitted
FROM patient_admissions
GROUP BY department
ORDER BY readmitted_stays DESC;
"""

# Requirement: LOS summary (overall + can be segmented later in dashboards).
AVG_LENGTH_OF_STAY_SQL = """
-- SQLite portability note: MEDIAN(...) is omitted here because many Python builds ship
-- with SQLite versions lacking that aggregate helper — AVG still answers the LOS prompt cleanly.
SELECT ROUND(AVG(length_of_stay), 2) AS avg_length_of_stay
FROM patient_admissions;
"""

# Requirement: diagnoses most associated with subsequent readmissions — sorted by descending Yes-count.
TOP_READMISSION_DIAGNOSES_SQL = """
SELECT diagnosis,
       SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END) AS readmitted_episodes,
       COUNT(*)                                                           AS episodes,
       ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           )                                                               AS pct_readmitted
FROM patient_admissions
GROUP BY diagnosis
ORDER BY readmitted_episodes DESC, pct_readmitted DESC;
"""


def fetch_table(conn: object) -> pd.DataFrame:
    """Load pandas-friendly datetimes straight from SQLite TEXT columns."""

    frame = pd.read_sql_query(
        FULL_TABLE_SQL,
        conn,
        parse_dates=["admission_date", "discharge_date"],
    )
    frame["department"] = frame["department"].astype("category")
    frame["readmitted_within_30_days"] = frame["readmitted_within_30_days"].astype(str)
    return frame


def run_reference_queries(conn: object) -> dict[str, pd.DataFrame]:
    """Bundle each portfolio SQL vignette — perfect for expandable peer review sections."""

    return {
        "total_patients": pd.read_sql_query(TOTAL_PATIENTS_SQL, conn),
        "readmission_pct": pd.read_sql_query(READMISSION_PERCENTAGE_SQL, conn),
        "dept_readmissions": pd.read_sql_query(DEPARTMENT_READMISSION_COUNTS_SQL, conn),
        "length_of_stay": pd.read_sql_query(AVG_LENGTH_OF_STAY_SQL, conn),
        "top_diag_readmits": pd.read_sql_query(TOP_READMISSION_DIAGNOSES_SQL, conn),
    }


def sqlite_connect(db_path: Path):
    """Beginner-oriented helper: wraps sqlite3.connect for clarity."""

    import sqlite3

    return sqlite3.connect(db_path)
