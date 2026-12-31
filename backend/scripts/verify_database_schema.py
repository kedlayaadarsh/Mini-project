"""Read-only verification of the Medi AI PostgreSQL schema.

This script only reads PostgreSQL catalog metadata through SQLAlchemy's
Inspector. It does not issue DDL or write application data.
Run from backend/: python scripts/verify_database_schema.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect
from sqlalchemy.engine import Connection

from app.database.session import engine
import app.models  # noqa: F401 - register the complete model metadata
from app.database.base import Base as DeclarativeBase

EXPECTED_TABLES = {
    "users",
    "patient_profiles",
    "prescriptions",
    "prescription_medicines",
    "medicines",
    "medicine_aliases",
    "medicine_information",
    "healthcare_records",
    "healthcare_documents",
    "reminders",
    "reminder_logs",
    "healthcare_facilities",
}

EXPECTED_COMPOSITE_FKS = {
    ("prescription_medicines", ("prescription_id", "patient_profile_id"), "prescriptions", ("id", "patient_profile_id")),
    ("reminders", ("prescription_medicine_id", "patient_profile_id"), "prescription_medicines", ("id", "patient_profile_id")),
    ("healthcare_documents", ("prescription_id", "patient_profile_id"), "prescriptions", ("id", "patient_profile_id")),
    ("healthcare_documents", ("healthcare_record_id", "patient_profile_id"), "healthcare_records", ("id", "patient_profile_id")),
}

ACTOR_FKS = {
    ("prescriptions", "created_by_user_id"),
    ("prescriptions", "verified_by_user_id"),
    ("prescription_medicines", "verified_by_user_id"),
    ("healthcare_records", "created_by_user_id"),
    ("healthcare_documents", "uploaded_by_user_id"),
    ("healthcare_documents", "verified_by_user_id"),
    ("reminder_logs", "action_recorded_by_user_id"),
}

OWNERSHIP_FKS = {
    ("patient_profiles", "owner_user_id"),
    ("healthcare_facilities", "bookmarked_by_user_id"),
}


def check(label: str, passed: bool, details: str = "") -> bool:
    print(f"{'PASS' if passed else 'FAIL'}  {label}" + (f" — {details}" if details else ""))
    return passed


def model_index_names() -> set[tuple[str, str]]:
    return {
        (table.name, index.name)
        for table in DeclarativeBase.metadata.tables.values()
        for index in table.indexes
        if index.name
    }


def model_check_names() -> set[tuple[str, str]]:
    from sqlalchemy import CheckConstraint

    return {
        (table.name, constraint.name)
        for table in DeclarativeBase.metadata.tables.values()
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint) and constraint.name
    }


def fk_signature(table_name: str, fk: dict) -> tuple:
    options = fk.get("options") or {}
    ondelete = options.get("ondelete")
    return (
        table_name,
        tuple(fk["constrained_columns"]),
        fk["referred_table"],
        tuple(fk["referred_columns"]),
        ondelete.upper() if ondelete else None,
    )


def expected_fk_signatures() -> set[tuple]:
    signatures = set()
    for table in DeclarativeBase.metadata.tables.values():
        for constraint in table.foreign_key_constraints:
            elements = list(constraint.elements)
            signatures.add(
                (
                    table.name,
                    tuple(element.parent.name for element in elements),
                    elements[0].column.table.name,
                    tuple(element.column.name for element in elements),
                    constraint.ondelete.upper() if constraint.ondelete else None,
                )
            )
    return signatures


def collect_actual_fks(inspector) -> tuple[set[tuple], dict[tuple[str, str], dict]]:
    signatures = set()
    by_column = {}
    for table_name in EXPECTED_TABLES:
        for fk in inspector.get_foreign_keys(table_name):
            signatures.add(fk_signature(table_name, fk))
            for column in fk["constrained_columns"]:
                by_column[(table_name, column)] = fk
    return signatures, by_column


def run_checks(connection: Connection) -> bool:
    inspector = inspect(connection)
    ok = True

    actual_tables = set(inspector.get_table_names())
    missing_tables = EXPECTED_TABLES - actual_tables
    ok &= check("all 12 tables exist", not missing_tables, f"missing={sorted(missing_tables)}" if missing_tables else "12 found")

    # If any required table is absent, later inspector queries cannot complete.
    present_tables = EXPECTED_TABLES & actual_tables
    if present_tables != EXPECTED_TABLES:
        print("FAIL  foreign key/constraint/index checks — skipped because required tables are missing")
        return False

    actual_fks, fk_by_column = collect_actual_fks(inspector)
    expected_fks = expected_fk_signatures()
    missing_fks = expected_fks - actual_fks
    ok &= check("all model foreign keys exist", not missing_fks, f"missing={len(missing_fks)}" if missing_fks else f"{len(expected_fks)} found")

    actual_composites = {
        (table, constrained, referred, referred_columns)
        for table, constrained, referred, referred_columns, _ in actual_fks
        if len(constrained) > 1
    }
    missing_composites = EXPECTED_COMPOSITE_FKS - actual_composites
    ok &= check("all four composite foreign keys exist in correct column order", not missing_composites, f"missing={missing_composites}" if missing_composites else "4 found")

    expected_indexes = model_index_names()
    actual_indexes = {
        (table, index["name"])
        for table in EXPECTED_TABLES
        for index in inspector.get_indexes(table)
        if index.get("name")
    }
    missing_indexes = expected_indexes - actual_indexes
    ok &= check("all 17 model indexes exist", len(expected_indexes) == 17 and not missing_indexes, f"expected={len(expected_indexes)}, missing={sorted(missing_indexes)}")

    expected_checks = model_check_names()
    actual_checks = {
        (table, constraint["name"])
        for table in EXPECTED_TABLES
        for constraint in inspector.get_check_constraints(table)
        if constraint.get("name")
    }
    missing_checks = expected_checks - actual_checks
    ok &= check("all model check constraints exist", not missing_checks, f"expected={len(expected_checks)}, missing={sorted(missing_checks)}")

    actor_ok = True
    actor_details = []
    for table, column in sorted(ACTOR_FKS):
        fk = fk_by_column.get((table, column))
        column_info = next(item for item in inspector.get_columns(table) if item["name"] == column)
        valid = fk is not None and (fk.get("options") or {}).get("ondelete", "").upper() == "SET NULL" and column_info["nullable"]
        actor_ok &= valid
        if not valid:
            actor_details.append(f"{table}.{column}")
    ok &= check("seven historical actor FKs are nullable SET NULL", actor_ok, f"issues={actor_details}" if actor_details else "7 verified")

    ownership_ok = True
    ownership_details = []
    for table, column in sorted(OWNERSHIP_FKS):
        fk = fk_by_column.get((table, column))
        column_info = next(item for item in inspector.get_columns(table) if item["name"] == column)
        valid = fk is not None and (fk.get("options") or {}).get("ondelete", "").upper() == "CASCADE" and not column_info["nullable"]
        ownership_ok &= valid
        if not valid:
            ownership_details.append(f"{table}.{column}")
    ok &= check("profile/facility ownership FKs are non-null CASCADE", ownership_ok, f"issues={ownership_details}" if ownership_details else "2 verified")

    return bool(ok)


def main() -> int:
    try:
        # This connection is used only by Inspector catalog queries.
        with engine.connect() as connection:
            success = run_checks(connection)
    except Exception as exc:
        # Avoid printing the exception text because drivers may include connection details.
        print(f"FAIL  database inspection could not run ({type(exc).__name__})")
        return 2
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
