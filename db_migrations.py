"""Versioned, additive database migrations for the AI opportunity platform."""

import argparse
import os
import sqlite3
from datetime import datetime, timezone


BASELINE_VERSION = 1
LATEST_VERSION = 7


def _table_exists(db, table):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def _columns(db, table):
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def _add_column(db, table, definition):
    name = definition.split()[0]
    if name not in _columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def _migration_002_data_safety(db):
    _add_column(db, "opportunities", "invalid_reason TEXT")
    _add_column(db, "opportunities", "deleted_at TEXT")
    _add_column(db, "opportunities", "deleted_by INTEGER")
    _add_column(db, "weekly_updates", "updated_at TEXT")
    _add_column(db, "visits", "updated_at TEXT")
    db.execute("UPDATE weekly_updates SET updated_at=created_at WHERE updated_at IS NULL")
    db.execute("UPDATE visits SET updated_at=created_at WHERE updated_at IS NULL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS record_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL CHECK(entity_type IN ('opportunity','weekly_update','visit')),
            entity_id INTEGER NOT NULL,
            opportunity_id INTEGER NOT NULL,
            action TEXT NOT NULL CHECK(action IN ('create','edit','delete','restore')),
            snapshot_json TEXT NOT NULL,
            changed_fields_json TEXT NOT NULL,
            changed_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(changed_by) REFERENCES users(id) ON DELETE SET NULL
        )"""
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_record_versions_opportunity ON record_versions(opportunity_id, created_at DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_record_versions_entity ON record_versions(entity_type, entity_id, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_opportunities_deleted ON opportunities(deleted_at, organization_id, grid_id)")


def _migration_003_case_library_metadata(db):
    """Add display metadata and an idempotent registry for curated imports."""
    if not _table_exists(db, "excellent_cases"):
        raise RuntimeError("数据库缺少优秀案例表，不能执行案例库迁移")
    _add_column(db, "excellent_cases", "region TEXT")
    _add_column(db, "excellent_cases", "key_technologies TEXT")
    db.execute(
        """CREATE TABLE IF NOT EXISTS data_imports (
            import_key TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            details TEXT
        )"""
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_cases_region ON excellent_cases(region)")


def _migration_004_remove_signed_stage(db):
    """Keep the signed status while normalizing the redundant current stage.

    Historical weekly updates and version snapshots are deliberately untouched.
    """
    db.execute("UPDATE opportunities SET stage='合同流程' WHERE stage='已签约'")


def _migration_005_xiaoban_deployment(db):
    _add_column(db, "opportunities", "local_deployed INTEGER NOT NULL DEFAULT 0 CHECK(local_deployed IN (0,1))")
    _add_column(db, "opportunities", "deployment_plan_path TEXT")
    _add_column(db, "opportunities", "deployment_plan_name TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS idx_visits_opportunity ON visits(opportunity_id)")


def _migration_006_xiaoban_deployment_review(db):
    db.execute("""CREATE TABLE IF NOT EXISTS xiaoban_deployment_reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opportunity_id INTEGER NOT NULL REFERENCES opportunities(id),
        deployed_on TEXT NOT NULL,
        description TEXT NOT NULL,
        evidence_path TEXT,
        evidence_name TEXT,
        submitted_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','returned')),
        reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        reviewed_at TEXT,
        review_note TEXT
    )""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_xiaoban_one_pending
        ON xiaoban_deployment_reviews(opportunity_id) WHERE status='pending'""")
    db.execute("""CREATE INDEX IF NOT EXISTS idx_xiaoban_review_history
        ON xiaoban_deployment_reviews(opportunity_id,id DESC)""")


def _migration_007_xiaoban_district_reports(db):
    db.execute("""CREATE TABLE IF NOT EXISTS xiaoban_district_reports (
        organization_id INTEGER NOT NULL REFERENCES organizations(id),
        week_key TEXT NOT NULL,
        content TEXT NOT NULL CHECK(length(trim(content)) BETWEEN 1 AND 300),
        updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (organization_id, week_key)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_xiaoban_district_report_week ON xiaoban_district_reports(week_key)")


MIGRATIONS = {
    2: ("data_safety_history_and_recycle_bin", _migration_002_data_safety),
    3: ("case_library_metadata_and_import_registry", _migration_003_case_library_metadata),
    4: ("remove_signed_opportunity_stage", _migration_004_remove_signed_stage),
    5: ("xiaoban_deployment", _migration_005_xiaoban_deployment),
    6: ("xiaoban_deployment_review", _migration_006_xiaoban_deployment_review),
    7: ("xiaoban_district_reports", _migration_007_xiaoban_district_reports),
}


def apply_migrations(db):
    """Apply pending migrations and return the versions applied in this call."""
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=60000")
    db.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )"""
    )
    applied = {row[0] for row in db.execute("SELECT version FROM schema_migrations")}
    if BASELINE_VERSION not in applied:
        required = {"organizations", "users", "opportunities", "weekly_updates", "visits"}
        missing = sorted(table for table in required if not _table_exists(db, table))
        if missing:
            raise RuntimeError("数据库缺少基础表，不能直接迁移：" + "、".join(missing))
        db.execute(
            "INSERT INTO schema_migrations(version,name,applied_at) VALUES (?,?,?)",
            (BASELINE_VERSION, "legacy_schema_baseline", datetime.now(timezone.utc).isoformat()),
        )
        db.commit()
        applied.add(BASELINE_VERSION)

    completed = []
    for version in sorted(MIGRATIONS):
        if version in applied:
            continue
        name, migration = MIGRATIONS[version]
        try:
            db.execute("BEGIN IMMEDIATE")
            migration(db)
            db.execute(
                "INSERT INTO schema_migrations(version,name,applied_at) VALUES (?,?,?)",
                (version, name, datetime.now(timezone.utc).isoformat()),
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        completed.append(version)
    return completed


def current_version(db):
    if not _table_exists(db, "schema_migrations"):
        return 0
    row = db.execute("SELECT COALESCE(MAX(version),0) FROM schema_migrations").fetchone()
    return row[0]


def main():
    parser = argparse.ArgumentParser(description="Apply versioned database migrations")
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    path = os.path.realpath(args.database)
    if not os.path.isfile(path):
        raise SystemExit("数据库文件不存在，迁移命令不会创建新的正式数据库")
    db = sqlite3.connect(path, timeout=60)
    try:
        versions = apply_migrations(db)
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"迁移后数据库完整性检查失败：{result}")
        print(f"MIGRATIONS_OK version={current_version(db)} applied={versions}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
