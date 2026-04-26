from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import settings
from .constants import NORMALIZED_KEYS
from .provider_catalog import merge_runtime_config, default_runtime_config


RUNTIME_CONFIG_KEY = "runtime_config"


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                project_name TEXT,
                filename TEXT NOT NULL,
                provider TEXT NOT NULL,
                provider_model TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                upload_path TEXT,
                metadata_json TEXT,
                extraction_warnings_json TEXT,
                extracted_text TEXT,
                raw_ai_response TEXT,
                config_snapshot_json TEXT,
                error TEXT
            )
            """
        )
        _ensure_column(conn, "jobs", "project_name", "TEXT")
        _ensure_column(conn, "jobs", "provider_model", "TEXT")
        _ensure_column(conn, "jobs", "config_snapshot_json", "TEXT")

        columns_sql = ",\n".join(f"{key} TEXT" for key in NORMALIZED_KEYS)
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS matrix_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                row_index INTEGER NOT NULL,
                {columns_sql},
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()

    _ensure_runtime_config()


def get_runtime_config() -> dict[str, Any]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT value_json FROM app_settings WHERE key = ?",
            (RUNTIME_CONFIG_KEY,),
        ).fetchone()
    stored = _json_or_default(row["value_json"], None) if row else None
    return merge_runtime_config(stored)


def save_provider_config(
    provider_name: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    options: dict[str, Any] | None = None,
    set_as_default: bool = False,
) -> dict[str, Any]:
    runtime_config = get_runtime_config()
    provider_config = runtime_config["providers"].setdefault(provider_name, {})

    if api_key is not None:
        if api_key.strip():
            provider_config["api_key"] = api_key.strip()
    if model is not None and model.strip():
        provider_config["model"] = model.strip()
    if base_url is not None:
        provider_config["base_url"] = base_url.strip().rstrip("/")
    if options:
        provider_options = provider_config.setdefault("options", {})
        provider_options.update(options)
    if set_as_default:
        runtime_config["default_provider"] = provider_name

    _save_runtime_config(runtime_config)
    return get_runtime_config()


def create_project(
    project_name: str,
    filename: str,
    provider: str,
    provider_model: str,
    upload_path: Path,
    config_snapshot: dict[str, Any],
) -> str:
    project_id = str(uuid.uuid4())
    now = _now()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                id, project_name, filename, provider, provider_model, status,
                created_at, updated_at, upload_path, config_snapshot_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                project_name,
                filename,
                provider,
                provider_model,
                "processing",
                now,
                now,
                str(upload_path),
                json.dumps(config_snapshot, ensure_ascii=False),
            ),
        )
        conn.commit()
    return project_id


def complete_project(
    project_id: str,
    metadata: dict[str, Any],
    warnings: list[str],
    extracted_text: str,
    raw_ai_response: str,
    rows: list[dict[str, str]],
) -> None:
    now = _now()
    with _connect() as conn:
        conn.execute("DELETE FROM matrix_items WHERE job_id = ?", (project_id,))
        for idx, row in enumerate(rows, start=1):
            values = [row.get(key, "") for key in NORMALIZED_KEYS]
            placeholders = ", ".join("?" for _ in values)
            conn.execute(
                f"""
                INSERT INTO matrix_items (
                    job_id, row_index, {", ".join(NORMALIZED_KEYS)}
                ) VALUES (?, ?, {placeholders})
                """,
                [project_id, idx, *values],
            )
        conn.execute(
            """
            UPDATE jobs
            SET status = ?, updated_at = ?, metadata_json = ?,
                extraction_warnings_json = ?, extracted_text = ?,
                raw_ai_response = ?, error = NULL
            WHERE id = ?
            """,
            (
                "completed",
                now,
                json.dumps(metadata, ensure_ascii=False),
                json.dumps(warnings, ensure_ascii=False),
                extracted_text,
                raw_ai_response,
                project_id,
            ),
        )
        conn.commit()


def fail_project(project_id: str, error: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ?, error = ? WHERE id = ?",
            ("failed", _now(), error, project_id),
        )
        conn.commit()


def get_project(project_id: str, include_raw: bool = False) -> dict[str, Any] | None:
    with _connect() as conn:
        project = conn.execute("SELECT * FROM jobs WHERE id = ?", (project_id,)).fetchone()
        if not project:
            return None
        items = conn.execute(
            "SELECT * FROM matrix_items WHERE job_id = ? ORDER BY row_index",
            (project_id,),
        ).fetchall()

    payload = _row_to_dict(project)
    payload["name"] = payload.get("project_name") or payload.get("filename")
    payload["metadata"] = _json_or_default(payload.pop("metadata_json", None), {})
    payload["extraction_warnings"] = _json_or_default(
        payload.pop("extraction_warnings_json", None), []
    )
    payload["config_snapshot"] = _json_or_default(
        payload.pop("config_snapshot_json", None), {}
    )
    payload["rows"] = [_item_row_to_dict(item) for item in items]
    if not include_raw:
        payload.pop("extracted_text", None)
        payload.pop("raw_ai_response", None)
    return payload


def list_projects(limit: int = 50) -> list[dict[str, Any]]:
    with _connect() as conn:
        projects = conn.execute(
            """
            SELECT jobs.*, COUNT(matrix_items.id) AS row_count
            FROM jobs
            LEFT JOIN matrix_items ON matrix_items.job_id = jobs.id
            GROUP BY jobs.id
            ORDER BY jobs.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    payload: list[dict[str, Any]] = []
    for project in projects:
        item = _row_to_dict(project)
        item["name"] = item.get("project_name") or item.get("filename")
        item["metadata"] = _json_or_default(item.pop("metadata_json", None), {})
        item["extraction_warnings"] = _json_or_default(
            item.pop("extraction_warnings_json", None), []
        )
        item["config_snapshot"] = _json_or_default(
            item.pop("config_snapshot_json", None), {}
        )
        item.pop("extracted_text", None)
        item.pop("raw_ai_response", None)
        payload.append(item)
    return payload


def create_job(filename: str, provider: str, upload_path: Path) -> str:
    runtime_config = get_runtime_config()
    provider_model = runtime_config["providers"][provider]["model"]
    default_name = _default_project_name(filename)
    return create_project(
        default_name,
        filename,
        provider,
        provider_model,
        upload_path,
        runtime_config["providers"][provider],
    )


def complete_job(
    job_id: str,
    metadata: dict[str, Any],
    warnings: list[str],
    extracted_text: str,
    raw_ai_response: str,
    rows: list[dict[str, str]],
) -> None:
    complete_project(job_id, metadata, warnings, extracted_text, raw_ai_response, rows)


def fail_job(job_id: str, error: str) -> None:
    fail_project(job_id, error)


def get_job(job_id: str, include_raw: bool = False) -> dict[str, Any] | None:
    return get_project(job_id, include_raw=include_raw)


def list_jobs(limit: int = 25) -> list[dict[str, Any]]:
    return list_projects(limit=limit)


def _default_project_name(filename: str) -> str:
    stem = Path(filename).stem.strip() or "proyecto"
    timestamp = datetime.now().strftime("%Y-%m-%d %H-%M")
    return f"{stem} - {timestamp}"


def _save_runtime_config(runtime_config: dict[str, Any]) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (
                RUNTIME_CONFIG_KEY,
                json.dumps(runtime_config, ensure_ascii=False),
                _now(),
            ),
        )
        conn.commit()


def _ensure_runtime_config() -> None:
    runtime_config = get_runtime_config()
    _save_runtime_config(runtime_config)


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_sql: str) -> None:
    columns = {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}")


def _item_row_to_dict(row: sqlite3.Row) -> dict[str, str]:
    source = _row_to_dict(row)
    return {key: source.get(key, "") for key in NORMALIZED_KEYS}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.database_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def _json_or_default(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
