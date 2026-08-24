# app/llm.py
"""
LLM integration — NVIDIA NIM (Llama 3.3 70B Instruct).

NVIDIA NIM exposes an OpenAI-compatible REST API, so we use the
openai SDK pointed at build.nvidia.com. No extra dependencies needed.

Get your free API key at: https://build.nvidia.com
"""

import re
import httpx
from openai import AsyncOpenAI
from app.config import settings
from app.models import TableInfo


# ── client ──────────────────────────────────────────────────────────────
client = AsyncOpenAI(
    api_key=settings.nvidia_api_key,
    base_url="https://integrate.api.nvidia.com/v1",
    http_client=httpx.AsyncClient(timeout=120.0),  # 120s to handle sequential RAG rebuild calls
)

MODEL = "meta/llama-3.2-3b-instruct"


# ── schema → DDL string ──────────────────────────────────────────────────
def schema_to_ddl(tables: list[TableInfo]) -> str:
    """Convert schema info into CREATE TABLE DDL that the model understands."""
    parts = []
    for table in tables:
        cols = []
        for col in table.columns:
            line = f"  {col.name} {col.type}"
            if col.key == "PRI":
                line += " PRIMARY KEY"
            if not col.nullable:
                line += " NOT NULL"
            if col.default is not None:
                line += f" DEFAULT {col.default}"
            cols.append(line)
        ddl = f"CREATE TABLE {table.table_name} (\n" + ",\n".join(cols) + "\n);"
        parts.append(ddl)
    return "\n\n".join(parts)


# ── system prompt ────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are an expert MySQL query writer.

Rules:
- Output ONLY the raw SQL query — no markdown, no backticks, no explanation.
- Write valid MySQL 8+ syntax.
- Use table aliases for readability.
- For aggregate queries always use GROUP BY correctly.
- Use DATE_FORMAT, DATE_SUB, NOW(), YEAR(), MONTH() for date operations.
- Always end the query with a semicolon.
- If the question cannot be answered with the available schema, output exactly: UNSUPPORTED_QUERY
"""


# ── main function ────────────────────────────────────────────────────────
async def generate_sql(
    question: str,
    schema: list[TableInfo],
    extra_context: str | None = None,
) -> str:
    """
    Send question + schema to NVIDIA NIM and return a clean SQL string.
    Raises ValueError if the model says the query is unsupported.
    """
    ddl = schema_to_ddl(schema)

    user_message = f"""Database schema (MySQL):

{ddl}

{"Additional context: " + extra_context if extra_context else ""}

Question: {question}"""

    response = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        temperature=0.1,      # low temp = deterministic SQL
        max_tokens=512,
    )

    raw = response.choices[0].message.content.strip()

    if "UNSUPPORTED_QUERY" in raw:
        raise ValueError(
            "The model could not answer this question with the available schema."
        )

    # Strip any accidental markdown fences the model might add
    sql = _clean_sql(raw)
    return sql


def _clean_sql(text: str) -> str:
    """Remove markdown code fences if the model wraps SQL in them."""
    # Remove ```sql ... ``` or ``` ... ```
    text = re.sub(r"```(?:sql)?\s*", "", text, flags=re.IGNORECASE)
    text = text.replace("```", "").strip()
    return text

async def fix_sql(
    original_sql: str,
    error_message: str,
    schema: list[TableInfo],
) -> str:
    """
    Send failed SQL + error back to LLM and ask it to fix it.
    Used for self-healing retry on execution failure.
    """
    ddl = schema_to_ddl(schema)

    user_message = f"""The following MySQL query failed with an error.
Fix it and return ONLY the corrected SQL query — no explanation, no markdown.

Database schema:
{ddl}

Failed SQL:
{original_sql}

Error:
{error_message}

Common mistakes to fix:
- UPDATE queries must use full table name: UPDATE products SET price=... not UPDATE p SET p.price=...
- DELETE queries must use full table name: DELETE FROM orders WHERE ... not DELETE FROM orders o WHERE o....
- Never use aliases in UPDATE or DELETE statements in MySQL
- Always end with semicolon
"""

    response = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        temperature=0.1,
        max_tokens=512,
    )

    raw = response.choices[0].message.content.strip()
    return _clean_sql(raw)