"""
Patient Readmission Analytics Dashboard — Streamlit entry point.

How to run locally (from the project root):

    pip install -r requirements.txt          # Step 1: install dependencies inside a virtualenv
    python -m src.generate_dataset           # Step 2: build the SQLite warehouse
    streamlit run app.py                     # Step 3: launch the interactive dashboard

`streamlit` also auto-bootstrap the database if SQLite is missing, but running the generator
explicitly keeps the onboarding story beginner-friendly for mentors reviewing your README.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Ensure `src.*` resolves when executing `streamlit run app.py` from the repo root.
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.generate_dataset import DEFAULT_DB_PATH, generate_patient_admissions, persist_to_sqlite
from src.queries import fetch_table, run_reference_queries, sqlite_connect

st.set_page_config(
    page_title="Patient Readmission Analytics Dashboard",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)


def ensure_database(db_path: Path) -> None:
    """Create SQLite artifacts on-demand so clones run with zero manual prep."""

    if db_path.exists():
        return
    cohort = generate_patient_admissions()
    persist_to_sqlite(cohort, db_path=db_path)


def inject_portfolio_styles() -> None:
    """Lightweight typography + KPI grid — keeps visuals portfolio-ready."""

    st.markdown(
        """
        <style>
            div.metric-shell {
                padding: .15rem .4rem 1rem;
            }
            div.metric-shell h1.hero-title {
                font-size:2.15rem !important;
                font-weight:700;
                letter-spacing:.01em;
                color:#08233A !important;
            }
            div.metric-shell .hero-caption {
                color:#4f6479;
                font-size:1.05rem;
            }
            div.metric-card-row {
                display:flex;
                flex-wrap:wrap;
                gap:1rem;
                margin:.5rem 0 1.6rem;
            }
            div.metric-card {
                background:linear-gradient(135deg,#F8FBFF,#F3F7FA);
                border:1px solid #E5EDF5;
                border-radius:14px;
                padding:1.25rem;
                flex:1 1 180px;
                min-width:180px;
                box-shadow:0 16px 40px rgba(8,51,93,0.08);
            }
            div.metric-card h3 {
                margin:0 0 .4rem;
                font-size:.8rem;
                letter-spacing:.05em;
                text-transform:uppercase;
                color:#5f7388;
                font-weight:650;
            }
            div.metric-card p {
                margin:0;
                font-size:1.72rem;
                font-weight:700;
                color:#0B3954;
                font-variant-numeric:tabular-nums;
            }
            div.metric-caption {
                margin-top:.45rem;
                font-size:.8rem;
                color:#6b7f94;
                line-height:1.35;
            }
            section.main .block-container {
                padding-top:1.05rem !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_metric_row(stats: list[tuple[str, str, str]]) -> None:
    """Render KPI cards without Streamlit primitives for finer visual control."""

    cards = "".join(
        f"""
        <div class="metric-card">
            <h3>{label}</h3>
            <p>{value}</p>
            {f'<div class="metric-caption">{caption}</div>' if caption else ""}
        </div>
        """
        for label, value, caption in stats
    )
    st.markdown(f'<div class="metric-card-row">{cards}</div>', unsafe_allow_html=True)


def assign_age_group(ages: pd.Series) -> pd.Series:
    """Map continuous ages → analyst-friendly strata for slicing charts/filters."""

    bins = [0, 39, 59, 74, 200]
    labels = ["18–39", "40–59", "60–74", "75 and older"]
    return pd.cut(ages, bins=bins, labels=labels, right=True, include_lowest=True).astype(str)


@st.cache_data(show_spinner="Loading SQLite warehouse…")
def load_admissions_cached(db_mtime: float) -> pd.DataFrame:
    """Streamlit caches the dataframe fingerprinted by SQLite mtime bumps."""

    conn = sqlite_connect(DEFAULT_DB_PATH)
    try:
        frame = fetch_table(conn)
    finally:
        conn.close()
    frame["age_group"] = assign_age_group(frame["age"])
    return frame


def apply_filters(frame: pd.DataFrame, departments: list[str], age_groups: list[str]) -> pd.DataFrame:
    """Sidebar selections flow through every KPI + chart downstream."""

    if not departments or not age_groups:
        # UX note: empty multiselects mean “no cohort selected” rather than silently showing all rows.
        return frame.head(0).copy()

    working = frame
    working = working[working["department"].isin(departments)]
    working = working[working["age_group"].isin(age_groups)]
    return working.copy()


def build_readmit_rate_bar(filtered: pd.DataFrame) -> go.Figure:
    """Grouped bar compares stay volume versus readmissions by department."""

    if filtered.empty:
        return px.bar(title="Insufficient data after filters.")

    rollup = filtered.groupby("department", as_index=False).agg(
        stays=("patient_id", "count"),
        readmits=(
            "readmitted_within_30_days",
            lambda s: int((s == "Yes").sum()),
        ),
    )
    rollup["readmission_rate_pct"] = 100.0 * rollup["readmits"] / rollup["stays"]

    tidy = rollup.melt(
        id_vars="department",
        value_vars=["stays", "readmits"],
        var_name="metric",
        value_name="cases",
    )
    tidy["metric"] = tidy["metric"].replace(
        {"stays": "All stays", "readmits": "Readmitted ≤30 days"},
    )

    palette = px.colors.qualitative.Safe[:2]
    fig = px.bar(
        tidy,
        x="department",
        y="cases",
        color="metric",
        barmode="group",
        labels={"department": "Department", "cases": "Inpatient episodes"},
        color_discrete_sequence=palette,
        title="Department workload vs. modeled readmissions",
    )
    fig.update_layout(
        height=470,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        bargap=0.18,
        legend_title_text="Episode type",
        margin=dict(t=62, r=26, l=54, b=120),
        xaxis=dict(tickangle=30),
        yaxis=dict(gridcolor="#EEF2F8"),
    )
    return fig


def build_readmission_rate_line(filtered: pd.DataFrame) -> go.Figure:
    """Line trace highlights departmental readmission percentages for benchmarking."""

    if filtered.empty:
        return px.line(title="Insufficient data after filters.")

    rollup = filtered.groupby("department", as_index=False).agg(
        stays=("patient_id", "count"),
        readmits=("readmitted_within_30_days", lambda s: int((s == "Yes").sum())),
    )
    rollup["pct"] = np.where(
        rollup["stays"].values > 0,
        100.0 * rollup["readmits"].values / rollup["stays"].values,
        0.0,
    )
    fig = px.line(
        rollup.sort_values("pct", ascending=False),
        x="department",
        y="pct",
        markers=True,
        labels={"pct": "% of stays flagged readmitted", "department": ""},
        title="Department readmission index (weighted by filtered cohort)",
    )
    fig.update_traces(line=dict(width=3, color="#0B7285"))
    fig.update_layout(
        height=420,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis=dict(range=[0, max(rollup["pct"].max() * 1.1, 5)], ticksuffix="%", gridcolor="#EEF2F8"),
        xaxis=dict(tickangle=32),
        margin=dict(t=60, r=20, l=54, b=120),
    )
    return fig


def build_age_readmit_bar(filtered: pd.DataFrame) -> go.Figure:
    """Second bar view explores age stratification (mirrors payer / population health lenses)."""

    if filtered.empty:
        return px.bar(title="Insufficient data after filters.")

    bucket_order = ["18–39", "40–59", "60–74", "75 and older"]
    rollup = filtered.groupby("age_group", as_index=False).agg(
        readmit_rate=(
            "readmitted_within_30_days",
            lambda s: 100.0 * (s == "Yes").mean(),
        ),
    )
    rollup["age_group"] = pd.Categorical(rollup["age_group"], categories=bucket_order, ordered=True)
    rollup = rollup.sort_values("age_group")

    fig = px.bar(
        rollup,
        x="age_group",
        y="readmit_rate",
        text_auto=".1f",
        labels={"age_group": "Age group", "readmit_rate": "% readmissions"},
        title="Readmissions by modeled age strata",
        color_discrete_sequence=["#1C7ED6"],
    )
    fig.update_traces(texttemplate="%{text}%", textposition="outside")
    fig.update_layout(
        height=460,
        yaxis=dict(range=[0, rollup["readmit_rate"].max() * 1.15 if len(rollup) else 5], ticksuffix="%"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=55, r=16, l=54, b=74),
        xaxis=dict(categoryorder="array", categoryarray=bucket_order),
    )
    return fig


def build_readmission_pie(filtered: pd.DataFrame) -> go.Figure:
    """Pie clarifies numerator/denominator balance for the simulated flag."""

    if filtered.empty:
        return px.pie(title="Insufficient data after filters.")

    counts = filtered["readmitted_within_30_days"].value_counts().reset_index(name="episodes")
    counts.columns = ["readmitted_flag", "episodes"]

    fig = px.pie(
        counts,
        names="readmitted_flag",
        values="episodes",
        hole=0.47,
        color="readmitted_flag",
        title="Balance of modeled 30-day readmissions",
        color_discrete_map={"Yes": "#D64545", "No": "#1F7A8C"},
    )
    fig.update_traces(textposition="outside", textinfo="percent+label")
    fig.update_layout(height=470, legend_title_text="≤30-day readmission", margin=dict(t=45, r=46, l=42, b=28))
    return fig


def build_department_mix_pie(filtered: pd.DataFrame) -> go.Figure:
    """Second pie reinforces where filtered volume concentrates clinically."""

    if filtered.empty:
        return px.pie(title="Insufficient data after filters.")

    mix = filtered.groupby("department").size().reset_index(name="stays")

    fig = px.pie(
        mix,
        names="department",
        values="stays",
        title="Share of inpatient stays · filtered cohort",
    )
    fig.update_traces(textinfo="percent+label", marker=dict(line=dict(color="#fff", width=1.05)))
    fig.update_layout(height=470, legend=dict(orientation="v"), margin=dict(t=45, r=32, l=42, b=24))
    return fig


ensure_database(DEFAULT_DB_PATH)
inject_portfolio_styles()

db_mtime = DEFAULT_DB_PATH.stat().st_mtime_ns

with st.sidebar:
    st.markdown("### Cohort filters")
    st.caption(
        "Synthetic admissions for learning demos — swap in governed PHI only via approved pipelines.",
    )

    cohort = load_admissions_cached(db_mtime)

    department_options = sorted(cohort["department"].astype(str).unique())
    age_options = ["18–39", "40–59", "60–74", "75 and older"]

    dept_filter = st.multiselect(
        "Departments",
        options=department_options,
        default=department_options,
    )
    age_filter = st.multiselect(
        "Age groups",
        options=age_options,
        default=age_options,
    )

    st.markdown("### Data maintenance")
    if st.button("Regenerate synthetic warehouse"):
        next_seed = st.session_state.get("rng_seed", 42) + 1
        st.session_state["rng_seed"] = next_seed
        refreshed = generate_patient_admissions(random_seed=next_seed)
        persist_to_sqlite(refreshed, db_path=DEFAULT_DB_PATH)
        st.cache_data.clear()
        st.rerun()

    st.markdown("---")
    st.markdown(
        f"**SQLite:** `{DEFAULT_DB_PATH}`  \n"
        f"**Annotated SQL:** `{PROJECT_ROOT / 'sql' / 'analytics_queries.sql'}`"
    )

filtered_cohort = apply_filters(cohort, dept_filter, age_filter)

distinct_patients = filtered_cohort["patient_id"].nunique()
stay_count = len(filtered_cohort)
readmit_pct = (
    100.0 * (filtered_cohort["readmitted_within_30_days"] == "Yes").sum() / stay_count if stay_count else 0.0
)
avg_los = filtered_cohort["length_of_stay"].mean(skipna=True) if stay_count else float("nan")
median_los = filtered_cohort["length_of_stay"].median(skipna=True) if stay_count else float("nan")

timeline_caption = ""
if not filtered_cohort.empty:
    rng_start = filtered_cohort["admission_date"].min()
    rng_end = filtered_cohort["discharge_date"].max()
    timeline_caption = f"Cohort admits span {rng_start:%Y-%m-%d} → {rng_end:%Y-%m-%d}"

st.markdown(
    """
    <div class="metric-shell">
      <div class="hero-caption" style="text-transform:uppercase;letter-spacing:.18em;font-size:.72rem;color:#75879b;">
          Clinical Informatics Portfolio
      </div>
      <h1 class="hero-title">Patient Readmission Analytics Dashboard</h1>
      <div class="hero-caption">
          Explore modeled 30-day readmissions with SQL-grounded KPIs · Streamlit analyst workspace
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

kpi_cards = [
    ("Distinct patients (filtered)", f"{distinct_patients:,}", timeline_caption or "Adjust sidebar filters."),
    ("Inpatient stays (filtered)", f"{stay_count:,}", "Each row mirrors one modeled discharge."),
    ("Readmissions ≤30 days", f"{readmit_pct:.1f}%", "Share where synthetic flag reads ‘Yes’."),
    ("Avg LOS (days)", f"{avg_los:.1f}" if stay_count else "–", "Mean length modeled from admit → discharge."),
    ("Median LOS (days)", f"{median_los:.1f}" if stay_count else "–", "Robust midpoint for LOS skew."),
]
render_metric_row(kpi_cards)

if filtered_cohort.empty:
    st.warning("No episodes match those filters — broaden department or age selections.")
else:
    top_row_left, top_row_right = st.columns((1.05, 0.95))
    with top_row_left:
        st.plotly_chart(build_readmit_rate_bar(filtered_cohort), use_container_width=True)
    with top_row_right:
        st.plotly_chart(build_readmission_pie(filtered_cohort), use_container_width=True)

    mid_left, mid_right = st.columns((1, 1))
    with mid_left:
        st.plotly_chart(build_readmission_rate_line(filtered_cohort), use_container_width=True)
    with mid_right:
        st.plotly_chart(build_age_readmit_bar(filtered_cohort), use_container_width=True)

    bot_left, bot_right = st.columns((1, 1))
    with bot_left:
        diag_top = (
            filtered_cohort[filtered_cohort["readmitted_within_30_days"] == "Yes"]
            .groupby("diagnosis")
            .size()
            .reset_index(name="readmissions")
            .sort_values("readmissions", ascending=False)
            .head(8)
        )
        if diag_top.empty:
            st.info("No readmitted stays in this cohort — broaden filters to surface diagnosis drivers.")
        else:
            diag_fig = px.bar(
                diag_top,
                x="readmissions",
                y="diagnosis",
                orientation="h",
                title="Leading diagnoses tied to modeled readmissions (top eight)",
                labels={"readmissions": "Episodes flagged Yes", "diagnosis": ""},
                color_discrete_sequence=["#E8590C"],
            )
            diag_fig.update_layout(
                height=500,
                yaxis=dict(autorange="reversed"),
                margin=dict(l=10, r=36, t=62, b=44),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
            )
            st.plotly_chart(diag_fig, use_container_width=True)
    with bot_right:
        st.plotly_chart(build_department_mix_pie(filtered_cohort), use_container_width=True)

with st.expander("SQL appendix · portfolio-ready excerpts"):
    st.markdown(
        "Walk recruiters through reproducible SQLite logic sourced from **`sql/analytics_queries.sql`** "
        "and executed safely here with **`pandas.read_sql_query`** — no PHI leaves your laptop.",
    )

    appendix_conn = sqlite_connect(DEFAULT_DB_PATH)
    try:
        appendix_frames = run_reference_queries(appendix_conn)
    finally:
        appendix_conn.close()

    for title, dataframe in appendix_frames.items():
        st.subheader(title.replace("_", " ").title())
        st.dataframe(dataframe, hide_index=True, use_container_width=True)

st.markdown(
    """
    ### Interpretation playbook (clinical informatics narration)

    - Pair **LOS + readmission rate KPIs** to spot departments where transitional care workflows may shorten return trips.
    - Use **department readmission contrasts** plus **leading diagnoses** to prioritize education bundles (medications,
      follow-up staffing, remote monitoring pilots).
    - Treat every insight as hypothesis-generating unless validated with governed attribution models and clinician review.
    """
)

st.caption(
    "Synthetic demo dataset only — not HIPAA-regulated PHI. Regenerate responsibly when publishing screenshots."
)
