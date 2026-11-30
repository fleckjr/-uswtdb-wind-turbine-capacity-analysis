"""Read-only database exploration: dataset summary, filter options and a
paginated, filtered turbine search. All filtering, counting and paging happen
in MySQL (parameterised SQL over v_turbine_detail); only one page of rows is
ever returned to the caller."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlalchemy import text

from .db import get_engine

# Columns returned to the browser (subset of v_turbine_detail).
BROWSE_COLUMNS = [
    "case_id", "project_name", "online_year", "manufacturer_name", "model_name", "rated_capacity_kw",
    "rotor_diameter_m", "hub_height_m", "total_height_m", "rotor_swept_area_m2", "is_offshore",
    "state_code", "county_name", "latitude", "longitude", "project_id",
]
SORTABLE = {"case_id", "online_year", "rated_capacity_kw", "rotor_diameter_m", "hub_height_m",
            "manufacturer_name", "project_name", "state_code"}
MAX_PAGE_SIZE = 500


@dataclass
class TurbineFilter:
    manufacturers: list[str] | None = None
    states: list[str] | None = None
    year_min: int | None = None
    year_max: int | None = None
    capacity_min: float | None = None
    capacity_max: float | None = None
    include_missing_capacity: bool = True
    offshore: str = "all"            # all | onshore | offshore
    project_search: str | None = None


def _where(f: TurbineFilter) -> tuple[str, dict]:
    clauses, params = [], {}
    if f.manufacturers:
        keys = [f"m{i}" for i in range(len(f.manufacturers))]
        clauses.append(f"manufacturer_name IN ({', '.join(':' + k for k in keys)})")
        params.update(dict(zip(keys, f.manufacturers)))
    if f.states:
        keys = [f"s{i}" for i in range(len(f.states))]
        clauses.append(f"state_code IN ({', '.join(':' + k for k in keys)})")
        params.update(dict(zip(keys, f.states)))
    if f.year_min is not None:
        clauses.append("online_year >= :ymin")
        params["ymin"] = int(f.year_min)
    if f.year_max is not None:
        clauses.append("online_year <= :ymax")
        params["ymax"] = int(f.year_max)
    cap = []
    if f.capacity_min is not None:
        cap.append("rated_capacity_kw >= :cmin")
        params["cmin"] = float(f.capacity_min)
    if f.capacity_max is not None:
        cap.append("rated_capacity_kw <= :cmax")
        params["cmax"] = float(f.capacity_max)
    if cap:
        cond = " AND ".join(cap)
        clauses.append(f"(({cond}) OR rated_capacity_kw IS NULL)" if f.include_missing_capacity else f"({cond})")
    elif not f.include_missing_capacity:
        clauses.append("rated_capacity_kw IS NOT NULL")
    if f.offshore == "onshore":
        clauses.append("is_offshore = 0")
    elif f.offshore == "offshore":
        clauses.append("is_offshore = 1")
    if f.project_search and f.project_search.strip():
        clauses.append("project_name LIKE :pname")
        params["pname"] = f"%{f.project_search.strip()}%"
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def search_turbines(f: TurbineFilter, page: int = 1, page_size: int = 50, sort_by: str = "case_id",
                    descending: bool = False, engine=None) -> tuple[pd.DataFrame, int]:
    """Return (one page of matching turbines, total number of matches)."""
    engine = engine or get_engine()
    page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
    page = max(1, int(page))
    if sort_by not in SORTABLE:
        raise ValueError(f"cannot sort by {sort_by!r}")
    where, params = _where(f)
    with engine.connect() as c:
        total = c.execute(text(f"SELECT COUNT(*) FROM v_turbine_detail{where}"), params).scalar()
        df = pd.read_sql(text(
            f"SELECT {', '.join(BROWSE_COLUMNS)} FROM v_turbine_detail{where} "
            f"ORDER BY {sort_by} {'DESC' if descending else 'ASC'}, case_id "
            f"LIMIT :lim OFFSET :off"), c, params={**params, "lim": page_size, "off": (page - 1) * page_size})
    return df, int(total)


def filter_options(engine=None) -> dict:
    """Distinct values for filter widgets, from MySQL."""
    engine = engine or get_engine()
    with engine.connect() as c:
        manus = [r[0] for r in c.execute(text("SELECT manufacturer_name FROM manufacturer ORDER BY manufacturer_name"))]
        states = pd.read_sql(text("""SELECT DISTINCT s.state_code, s.state_name FROM state s
                                     JOIN county c ON c.state_code = s.state_code ORDER BY s.state_code"""), c)
        all_states = pd.read_sql(text("SELECT state_code, state_name, census_region FROM state ORDER BY state_code"), c)
        yr = c.execute(text("SELECT MIN(online_year), MAX(online_year) FROM project")).one()
        cap = c.execute(text("SELECT MIN(rated_capacity_kw), MAX(rated_capacity_kw) FROM turbine")).one()
        models = pd.read_sql(text("""SELECT m.manufacturer_name, tm.model_name FROM turbine_model tm
                                     LEFT JOIN manufacturer m USING (manufacturer_id)
                                     WHERE tm.model_name IS NOT NULL ORDER BY m.manufacturer_name, tm.model_name"""), c)
    return {"manufacturers": manus, "states_with_turbines": states, "all_states": all_states,
            "year_range": (int(yr[0]), int(yr[1])), "capacity_range": (int(cap[0]), int(cap[1])), "models": models}


def dataset_summary(engine=None) -> dict:
    """Headline counts for the dashboard, all computed by MySQL."""
    engine = engine or get_engine()
    with engine.connect() as c:
        row = c.execute(text("""
            SELECT (SELECT COUNT(*) FROM turbine)                                   AS turbines,
                   (SELECT COUNT(rated_capacity_kw) FROM turbine)                   AS turbines_with_capacity,
                   (SELECT COUNT(*) FROM project)                                   AS projects,
                   (SELECT COUNT(*) FROM manufacturer)                              AS manufacturers,
                   (SELECT COUNT(*) FROM turbine_model WHERE model_name IS NOT NULL) AS turbine_models,
                   (SELECT COUNT(DISTINCT state_code) FROM county)                  AS states,
                   (SELECT COUNT(*) FROM county)                                    AS counties,
                   (SELECT SUM(is_offshore) FROM turbine)                           AS offshore_turbines,
                   (SELECT ROUND(SUM(rated_capacity_kw) / 1e6, 2) FROM turbine)     AS total_capacity_gw,
                   (SELECT ROUND(AVG(rated_capacity_kw), 1) FROM turbine)           AS avg_capacity_kw,
                   (SELECT MIN(online_year) FROM project)                           AS first_year,
                   (SELECT MAX(online_year) FROM project)                           AS last_year,
                   (SELECT COUNT(*) FROM v_ml_training_set)                         AS ml_training_rows,
                   (SELECT COUNT(*) FROM prediction)                                AS predictions
        """)).mappings().one()
        run = c.execute(text("""SELECT run_id, finished_at, rows_read, rows_rejected, values_cleaned, source_sha256
                                FROM ingestion_run WHERE status = 'success' ORDER BY run_id DESC LIMIT 1""")).mappings().first()
        tables = pd.read_sql(text("""SELECT table_name, table_type, table_rows AS approx_rows
                                     FROM information_schema.tables WHERE table_schema = DATABASE()
                                     ORDER BY table_type, table_name"""), c)
        version = c.execute(text("SELECT VERSION()")).scalar()
    out = {k: (float(v) if k in ("total_capacity_gw", "avg_capacity_kw") else (int(v) if v is not None else None))
           for k, v in row.items()}
    out["last_ingestion"] = dict(run) if run else None
    out["schema_objects"] = tables
    out["mysql_version"] = version
    return out
