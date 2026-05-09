# Patient Readmission Analytics Dashboard

Beginner-oriented **clinical informatics** portfolio piece: simulated inpatient stays stored in **SQLite**, analyzed with textbook **SQL** plus **pandas**, and surfaced through a polished **Streamlit** executive layout (KPI tiles, dual bar insights, contrasting pies, and stratified cohort filters).

## Disclaimer

All patients, diagnoses, timelines, and readmission indicators are fabricated for education. Patterns echo well-known cohorting ideas (riskier diagnoses yielding higher modeled return rates). **Do not** treat this artifact as HIPAA-regulated data or cite it when describing performance at a live organization.

## What you’ll practice

| Layer | Skill |
| --- | --- |
| Python + NumPy/pandas | Build synthetic realism, reshape cohorts |
| SQLite | Persist rows, constrain columns, reuse SQL |
| Streamlit | Communicate KPIs visually for non-technical partners |

## Repo layout

```text
emergency_room_wait_dashboard/
├── README.md                      # Orientation + onboarding
├── requirements.txt               # Pip dependencies (Streamlit-first)
├── app.py                         # Dashboard entry point
├── data/                          # Populated locally with SQLite (ignored in git)
│   └── .gitkeep
├── sql/
│   └── analytics_queries.sql      # Human-readable analytic statements
└── src/
    ├── __init__.py
    ├── generate_dataset.py        # Synthetic generator + SQLite loader
    └── queries.py                 # SQL strings mirrored in Streamlit appendix
```

> **Naming note:** the folder retains a legacy slug from an earlier visualization concept; inside, every script/README now aligns with **Patient Readmission Analytics**.

## Quick start

```bash
cd emergency_room_wait_dashboard
python3 -m venv .venv              # Recommended isolation for beginners
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt

# Build SQLite warehouse locally (explicit step keeps reproducibility obvious)
python -m src.generate_dataset

# Explore the dashboard — your browser opens automatically
streamlit run app.py
```

`app.py` will create `data/readmission_analytics.db` automatically if absent, yet running `python -m src.generate_dataset` first mirrors what you’d document inside a regulated ETL playbook.

Optional generator flags:

```bash
python -m src.generate_dataset --rows 5200 --seed 7 --output data/demo_readmissions.db
```

Point `DEFAULT_DB_PATH` inside `src/generate_dataset.py` **or** refactor to an environment variable if you need alternate warehouses.

## Dataset schema (`patient_admissions`)

| Column | Description |
| --- | --- |
| `patient_id` | Synthetic surrogate; repeats across admissions to mirror multi-visit cadence |
| `age` | Integer years (portfolio-safe range ~22–94) |
| `gender` | `Female`, `Male`, `Other / Unspecified` |
| `department` | Modeled inpatient service line |
| `diagnosis` | High-level admitting problem label |
| `admission_date` | ISO text stored as `TEXT` (`YYYY-MM-DD`) |
| `discharge_date` | ISO discharge anchor |
| `readmitted_within_30_days` | `Yes` / `No` flag — synthetic proxy for CMS-style readmissions |
| `length_of_stay` | Whole-day count derived from modeled admit/discharge deltas |

During dashboard prep we also derive an `age_group` column in-memory for slicing.

## Portfolio SQL vignettes (`sql/analytics_queries.sql`)

1. **Distinct patients vs. inpatient stays**
2. **Readmission percentage** — Yes-count ÷ denominator
3. **Department-wise readmission counts (+ rate)**
4. **Average LOS** — succinct throughput metric beginner-friendly everywhere SQLite ships
5. **Top diagnoses** associated with modeled readmissions

`src/queries.py` echoes the identical statements so the Streamlit “SQL appendix” reads directly from the warehouse via `pandas.read_sql_query`.

## Dashboard anatomy

- KPI row: filtered distinct patients, stay volume, readmission %, mean/median LOS
- Sidebar filters: inpatient department + modeled age strata
- Bar insights: departmental workload/readmission juxtaposition + age strata readmission percentages + trending index line across departments + top diagnoses funnel
- Pies: readmission outcome mix + departmental share of filtered volume
- SQL appendix embed: tabular proofs for interview walkthroughs

## Next steps toward production-grade analytics

- Replace fabricated rows with PHI ingested behind IRB approvals and governed consent.
- Harmonize diagnoses to ICD-10 / SNOMED concepts and join payer + social determinant metadata.
- Add confidence intervals via bootstrap or Bayesian shrinkage models before tying dollars to dashboards.

## License

MIT unless your institution dictates otherwise — swap wording as needed before publishing publicly.
