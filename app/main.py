from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.llm import generate_sql, fix_sql
import time

from app.models import (
    GenerateRequest, GenerateResponse,
    DryRunRequest, DryRunResponse,
    ExecuteRequest, ExecuteResponse,
    QueryRequest, QueryResponse,
    SchemaResponse, HealthResponse,
    QueryLog, QueryLogsResponse,
)
from app.llm import generate_sql
from app.database import (
    execute_query, get_schema, test_connection,
    get_query_type, dry_run_query, log_query,
)


app = FastAPI(
    title="SQL Query Gen",
    description="Convert plain English to MySQL — with dry-run preview before execution",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    print("🚀 Starting NL→MySQL service...")
    if not test_connection():
        print("⚠️  MySQL connection failed — check your .env settings")
    else:
        print("✅ MySQL connected")


@app.on_event("shutdown")
def shutdown():
    print("🛑 Shutting down...")


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check():
    db_ok = test_connection()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        db_connected=db_ok,
        model="meta/llama-3.3-70b-instruct",
    )


@app.get("/schema", response_model=SchemaResponse, tags=["Database"])
def fetch_schema():
    try:
        return SchemaResponse(tables=get_schema())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Step 1: Generate SQL ──────────────────────────────────────────────────
@app.post("/generate", response_model=GenerateResponse, tags=["Query"])
async def generate(request: GenerateRequest):
    """Converts plain English to SQL. Nothing is executed."""
    start = time.perf_counter()
    try:
        schema = get_schema()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Schema fetch failed: {e}")
    try:
        sql = await generate_sql(
            question=request.question,
            schema=schema,
            extra_context=request.context,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM error: {e}")

    latency = round((time.perf_counter() - start) * 1000, 1)
    query_type = get_query_type(sql)

    # ── log generation (not yet executed) ────────────────────────────────
    log_query(
        question=request.question,
        generated_sql=sql,
        query_type=query_type,
        executed=False,
        latency_ms=latency,
    )

    return GenerateResponse(
        question=request.question,
        sql=sql,
        query_type=query_type,
        latency_ms=latency,
        model="meta/llama-3.3-70b-instruct",
    )


# ── Step 2: Dry Run Preview ───────────────────────────────────────────────
@app.post("/dryrun", response_model=DryRunResponse, tags=["Query"])
def dryrun(request: DryRunRequest):
    """
    Shows a safe preview of what the SQL will do — without executing it.
    DELETE → shows rows to be deleted
    UPDATE → shows rows to be updated
    DROP   → shows table data about to be lost
    INSERT → shows current table state
    SELECT → runs directly, already safe
    """
    query_type = get_query_type(request.sql)
    preview_sql, description = dry_run_query(request.sql)

    preview_results = None
    preview_row_count = None
    preview_available = preview_sql is not None

    if preview_sql:
        try:
            rows, count, _ = execute_query(
                preview_sql, limit=request.result_limit
            )
            preview_results = rows
            preview_row_count = count
        except Exception as e:
            description += f" (Preview query failed: {e})"
            preview_available = False

    return DryRunResponse(
        original_sql=request.sql,
        query_type=query_type,
        preview_sql=preview_sql,
        preview_description=description,
        preview_results=preview_results,
        preview_row_count=preview_row_count,
        preview_available=preview_available,
    )


# ── Step 3: Execute ───────────────────────────────────────────────────────
@app.post("/execute", response_model=ExecuteResponse, tags=["Query"])
async def execute(request: ExecuteRequest):
    """
    Executes confirmed SQL. If it fails, automatically retries
    with LLM-fixed SQL (self-healing retry).
    """
    start = time.perf_counter()
    query_type = get_query_type(request.sql)
    retried = False
    final_sql = request.sql

    # ── First attempt ─────────────────────────────────────────────────────
    try:
        rows, count, query_type = execute_query(request.sql, limit=request.result_limit)
        latency = round((time.perf_counter() - start) * 1000, 1)

        log_query(
            question="",
            generated_sql=request.sql,
            query_type=query_type,
            executed=True,
            success=True,
            rows_affected=count,
            latency_ms=latency,
        )

        return ExecuteResponse(
            sql=request.sql,
            query_type=query_type,
            results=rows,
            row_count=count,
            latency_ms=latency,
            retried=False,
            retry_sql=None,
        )

    except Exception as first_error:
        error_msg = str(first_error)
        print(f"⚠️  First attempt failed: {error_msg}")
        print("🔄 Retrying with LLM fix...")

    # ── Auto retry with LLM fix ───────────────────────────────────────────
    try:
        schema = get_schema()
        fixed_sql = await fix_sql(
            original_sql=request.sql,
            error_message=error_msg,
            schema=schema,
        )
        print(f"🔧 Fixed SQL: {fixed_sql}")

        rows, count, query_type = execute_query(fixed_sql, limit=request.result_limit)
        latency = round((time.perf_counter() - start) * 1000, 1)
        retried = True
        final_sql = fixed_sql

        log_query(
            question="",
            generated_sql=fixed_sql,
            query_type=query_type,
            executed=True,
            success=True,
            rows_affected=count,
            latency_ms=latency,
            error_msg=f"Auto-fixed from: {error_msg}",
        )

        return ExecuteResponse(
            sql=fixed_sql,
            query_type=query_type,
            results=rows,
            row_count=count,
            latency_ms=latency,
            retried=True,
            retry_sql=request.sql,
        )

    except Exception as second_error:
        latency = round((time.perf_counter() - start) * 1000, 1)

        log_query(
            question="",
            generated_sql=request.sql,
            query_type=query_type,
            executed=True,
            success=False,
            error_msg=str(second_error),
            latency_ms=latency,
        )

        raise HTTPException(
            status_code=400,
            detail=f"Query failed after auto-retry. Original: {error_msg} | After fix: {str(second_error)}"
        )

    latency = round((time.perf_counter() - start) * 1000, 1)

    # ── log successful execution ──────────────────────────────────────────
    log_query(
        question="",
        generated_sql=request.sql,
        query_type=query_type,
        executed=True,
        success=True,
        rows_affected=count,
        latency_ms=latency,
    )

    return ExecuteResponse(
        sql=request.sql,
        query_type=query_type,
        results=rows,
        row_count=count,
        latency_ms=latency,
    )


# ── Query Logs endpoint ───────────────────────────────────────────────────
@app.get("/logs", response_model=QueryLogsResponse, tags=["Logs"])
def get_logs(limit: int = 50):
    """Return recent query logs for analysis."""
    try:
        from app.database import _get_connection
        conn = _get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, question, generated_sql, query_type,
                   executed, success, error_msg, rows_affected,
                   latency_ms,
                   DATE_FORMAT(created_at, '%Y-%m-%dT%H:%i:%s') AS created_at
            FROM query_logs
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        return QueryLogsResponse(logs=rows, total=len(rows))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Legacy /query ─────────────────────────────────────────────────────────
@app.post("/query", response_model=QueryResponse, tags=["Query"])
async def natural_language_query(request: QueryRequest):
    start = time.perf_counter()
    try:
        schema = get_schema()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Schema fetch failed: {e}")
    try:
        sql = await generate_sql(
            question=request.question,
            schema=schema,
            extra_context=request.context,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM error: {e}")

    results = None
    row_count = None
    execution_error = None

    if request.execute:
        try:
            results, row_count, _ = execute_query(sql, limit=request.result_limit)
        except Exception as e:
            execution_error = str(e)

    return QueryResponse(
        question=request.question,
        sql=sql,
        results=results,
        row_count=row_count,
        execution_error=execution_error,
        latency_ms=round((time.perf_counter() - start) * 1000, 1),
        model="meta/llama-3.3-70b-instruct",
    )