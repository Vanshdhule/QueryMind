"""
MySQL connectivity using mysql-connector-python.
Connection pooling is used so every FastAPI request gets a connection
from the pool without the overhead of reconnecting each time.
"""

import re
import mysql.connector
from mysql.connector import pooling, Error
from typing import Any
from app.config import settings
from app.models import TableInfo, ColumnInfo


# ── connection pool ──────────────────────────────────────────────────────
_pool: pooling.MySQLConnectionPool | None = None


def _get_pool() -> pooling.MySQLConnectionPool:
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="nl2mysql_pool",
            pool_size=5,
            host=settings.db_host,
            port=settings.db_port,
            database=settings.db_name,
            user=settings.db_user,
            password=settings.db_password,
            autocommit=False,
            connection_timeout=10,
        )
    return _pool


def _get_connection():
    return _get_pool().get_connection()


# ── health check ─────────────────────────────────────────────────────────
def test_connection() -> bool:
    try:
        conn = _get_connection()
        conn.close()
        return True
    except Error:
        return False


# ── schema introspection ─────────────────────────────────────────────────
def get_schema() -> list[TableInfo]:
    conn = _get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = %s
              AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
            """,
            (settings.db_name,),
        )
        tables = [row["TABLE_NAME"] for row in cursor.fetchall()]
        result: list[TableInfo] = []
        for table_name in tables:
            cursor.execute(
                """
                SELECT
                    COLUMN_NAME    AS name,
                    COLUMN_TYPE    AS type,
                    IS_NULLABLE    AS nullable,
                    COLUMN_KEY     AS `key`,
                    COLUMN_DEFAULT AS `default`
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = %s
                  AND TABLE_NAME   = %s
                ORDER BY ORDINAL_POSITION
                """,
                (settings.db_name, table_name),
            )
            columns = [
                ColumnInfo(
                    name=row["name"],
                    type=row["type"],
                    nullable=(row["nullable"] == "YES"),
                    key=row["key"] or None,
                    default=str(row["default"]) if row["default"] is not None else None,
                )
                for row in cursor.fetchall()
            ]
            result.append(TableInfo(table_name=table_name, columns=columns))
        return result
    finally:
        cursor.close()
        conn.close()


# ── get query type ────────────────────────────────────────────────────────
def get_query_type(sql: str) -> str:
    return sql.strip().split()[0].upper()


# ── dry run ───────────────────────────────────────────────────────────────
def dry_run_query(sql: str) -> tuple[str | None, str]:
    """
    Convert any SQL into a safe read-only preview query.
    Returns (preview_sql, description)
    """
    sql_stripped = sql.strip().rstrip(";").strip()
    sql_upper = sql_stripped.upper()
    query_type = get_query_type(sql_stripped)

    if query_type in ("SELECT", "WITH"):
        return sql_stripped + ";", "Showing query results directly — read-only, safe."

    elif query_type == "DELETE":
        sql_stripped_clean = sql_stripped

        # Handle non-standard: DELETE alias FROM table [alias] WHERE ...
        # e.g. DELETE o FROM orders o WHERE o.status = 'cancelled'
        nonstandard = re.search(
            r"DELETE\s+\w+\s+FROM\s+(\w+)(?:\s+(?:AS\s+)?\w+)?\s*(WHERE\s+.+)?$",
            sql_stripped,
            re.IGNORECASE | re.DOTALL,
        )
        standard = re.search(
            r"DELETE\s+FROM\s+(\w+)(?:\s+(?:AS\s+)?\w+)?\s*(WHERE\s+.+)?$",
            sql_stripped,
            re.IGNORECASE | re.DOTALL,
        )

        match = nonstandard or standard
        if match:
            table_name   = match.group(1)
            where_clause = match.group(2) or ""
            where_clean  = re.sub(r"\b\w+\.", "", where_clause)
            preview      = f"SELECT * FROM {table_name} {where_clean};".strip()
            return preview, f"Rows that will be DELETED from `{table_name}`"
        return None, "Could not parse DELETE — review SQL carefully."

    elif query_type == "UPDATE":
        # Handle: UPDATE tablename [AS] [alias] SET ... WHERE ...
        match = re.search(
            r"UPDATE\s+(\w+)(?:\s+(?:AS\s+)?\w+)?\s+SET\s+.+?(WHERE\s+.+)?$",
            sql_stripped,
            re.IGNORECASE | re.DOTALL,
        )
        if match:
            table_name   = match.group(1)
            where_clause = match.group(2) or ""
            where_clean  = re.sub(r"\b\w+\.", "", where_clause)
            preview      = f"SELECT * FROM {table_name} {where_clean};".strip()
            return preview, f"Rows that will be UPDATED in `{table_name}` (showing current values)"
        return None, "Could not parse UPDATE — review SQL carefully."

    elif query_type == "DROP":
        match = re.search(r"DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(\w+)", sql_stripped, re.IGNORECASE)
        if match:
            table_name = match.group(1)
            preview = f"SELECT * FROM {table_name} LIMIT 5;"
            return preview, f"Table `{table_name}` will be permanently DROPPED — preview of its data"
        return None, "Could not parse DROP — review SQL carefully."

    elif query_type == "TRUNCATE":
        match = re.search(r"TRUNCATE\s+(?:TABLE\s+)?(\w+)", sql_stripped, re.IGNORECASE)
        if match:
            table_name = match.group(1)
            preview = f"SELECT COUNT(*) AS total_rows_to_be_deleted FROM {table_name};"
            return preview, f"ALL rows in `{table_name}` will be deleted by TRUNCATE"
        return None, "Could not parse TRUNCATE — review SQL carefully."

    elif query_type == "INSERT":
        match = re.search(r"INSERT\s+INTO\s+(\w+)", sql_stripped, re.IGNORECASE)
        if match:
            table_name = match.group(1)
            preview = f"SELECT * FROM {table_name} ORDER BY id DESC LIMIT 5;"
            return preview, f"Current rows in `{table_name}` — your INSERT will add new rows"
        return None, "Preview not available for this INSERT."

    elif query_type == "ALTER":
        match = re.search(r"ALTER\s+TABLE\s+(\w+)", sql_stripped, re.IGNORECASE)
        if match:
            table_name = match.group(1)
            preview = f"DESCRIBE {table_name};"
            return preview, f"Current structure of `{table_name}` — ALTER will modify this"
        return None, "Could not parse ALTER — review SQL carefully."

    else:
        return None, f"No dry-run preview available for {query_type}."


# ── execute any SQL ───────────────────────────────────────────────────────
def execute_query(sql: str, limit: int = 100) -> tuple[list[dict[str, Any]] | None, int | None, str]:
    """
    Execute ANY SQL with transaction support.
    SELECT  -> returns rows
    Others  -> commits and returns affected row count
    """
    conn = _get_connection()
    cursor = conn.cursor(dictionary=True)
    query_type = get_query_type(sql)

    try:
        cursor.execute(sql)

        if query_type in ("SELECT", "WITH", "DESCRIBE", "SHOW"):
            rows = cursor.fetchmany(limit)
            rows = [_serialize_row(r) for r in rows]
            conn.commit()
            return rows, len(rows), query_type
        else:
            conn.commit()
            affected = cursor.rowcount
            return None, affected, query_type

    except Exception as e:
        conn.rollback()
        raise e

    finally:
        cursor.close()
        conn.close()


# ── serialize row ─────────────────────────────────────────────────────────
def _serialize_row(row: dict) -> dict[str, Any]:
    import datetime, decimal
    result = {}
    for k, v in row.items():
        if isinstance(v, (datetime.date, datetime.datetime)):
            result[k] = v.isoformat()
        elif isinstance(v, decimal.Decimal):
            result[k] = float(v)
        elif isinstance(v, bytes):
            result[k] = v.decode("utf-8", errors="replace")
        else:
            result[k] = v
    return result


# ── query logging ─────────────────────────────────────────────────────────
def log_query(
    question: str,
    generated_sql: str,
    query_type: str,
    executed: bool = False,
    success: bool = None,
    error_msg: str = None,
    rows_affected: int = None,
    latency_ms: float = None,
) -> None:
    """Log every query attempt to query_logs table."""
    try:
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO query_logs
                (question, generated_sql, query_type, executed,
                 success, error_msg, rows_affected, latency_ms)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (question, generated_sql, query_type, executed,
             success, error_msg, rows_affected, latency_ms),
        )
        conn.commit()
        cursor.close()
        conn.close()
    except Exception:
        pass  # never let logging crash the main flow