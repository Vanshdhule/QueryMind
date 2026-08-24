# app\models.py
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


# ── Generate ──────────────────────────────────────────────────────────────
class GenerateRequest(BaseModel):
    question: str = Field(..., example="Delete all cancelled orders")
    context: Optional[str] = Field(default=None)


class GenerateResponse(BaseModel):
    question: str
    sql: str
    query_type: str
    latency_ms: float
    model: str


# ── Dry Run ───────────────────────────────────────────────────────────────
class DryRunRequest(BaseModel):
    sql: str = Field(..., example="DELETE FROM orders WHERE status = 'cancelled';")
    result_limit: int = Field(default=100, ge=1, le=1000)


class DryRunResponse(BaseModel):
    original_sql: str
    query_type: str
    preview_sql: Optional[str] = None
    preview_description: str
    preview_results: Optional[List[Dict[str, Any]]] = None
    preview_row_count: Optional[int] = None
    preview_available: bool


# ── Execute ───────────────────────────────────────────────────────────────
class ExecuteRequest(BaseModel):
    sql: str = Field(..., example="DELETE FROM orders WHERE status = 'cancelled';")
    result_limit: int = Field(default=100, ge=1, le=1000)


class ExecuteResponse(BaseModel):
    sql: str
    query_type: str
    results: Optional[List[Dict[str, Any]]] = None
    row_count: Optional[int] = None
    latency_ms: float
    retried: bool = False
    retry_sql: Optional[str] = None


# ── Legacy /query ─────────────────────────────────────────────────────────
class QueryRequest(BaseModel):
    question: str = Field(..., example="Show me the top 5 customers by total order value")
    execute: bool = Field(default=True)
    result_limit: int = Field(default=100, ge=1, le=1000)
    context: Optional[str] = Field(default=None)


class QueryResponse(BaseModel):
    question: str
    sql: str
    results: Optional[List[Dict[str, Any]]] = None
    row_count: Optional[int] = None
    execution_error: Optional[str] = None
    latency_ms: float
    model: str


# ── Shared ────────────────────────────────────────────────────────────────
class ColumnInfo(BaseModel):
    name: str
    type: str
    nullable: bool
    key: Optional[str] = None
    default: Optional[str] = None


class TableInfo(BaseModel):
    table_name: str
    columns: List[ColumnInfo]


class SchemaResponse(BaseModel):
    tables: List[TableInfo]


class HealthResponse(BaseModel):
    status: str
    db_connected: bool
    model: str


# ── Query Logs ────────────────────────────────────────────────────────────
class QueryLog(BaseModel):
    id: int
    question: str
    generated_sql: str
    query_type: str
    executed: bool
    success: Optional[bool] = None
    error_msg: Optional[str] = None
    rows_affected: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: str


class QueryLogsResponse(BaseModel):
    logs: List[QueryLog]
    total: int