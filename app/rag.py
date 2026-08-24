# app/rag.py
"""
Schema-Aware RAG Pipeline for QueryMind.
Works on ANY MySQL schema — domain hints are inferred dynamically
by the LLM at index-build time, not hardcoded per company.

Auto-rebuild: the index tracks a fingerprint of the schema it was
built from. If the live schema changes, the index is detected as
stale and rebuilt automatically on the next request.
"""

import hashlib
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from app.models import TableInfo

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
COLLECTION_NAME = "schema_tables"
INDEX_DIR       = "./schema_index"
FINGERPRINT_ID  = "__schema_fingerprint__"

_embedder:  SentenceTransformer = None
_client:    chromadb.Client     = None
_collection                     = None


def _get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        print("📦 Loading embedding model...")
        _embedder = SentenceTransformer(EMBEDDING_MODEL)
    return _embedder


def _get_collection():
    global _client, _collection
    if _collection is None:
        _client = chromadb.PersistentClient(
            path=INDEX_DIR,
            settings=Settings(anonymized_telemetry=False),
        )
        _collection = _client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


# ── basic text (no LLM needed) ───────────────────────────────────────────
def table_to_text_basic(table: TableInfo) -> str:
    col_parts = []
    for col in table.columns:
        col_type = col.type.split("(")[0]
        extras = []
        if col.key == "PRI":
            extras.append("primary key")
        if not col.nullable:
            extras.append("not null")
        extra_str = ", ".join(extras)
        col_parts.append(
            f"{col.name} ({col_type}){' — ' + extra_str if extra_str else ''}"
        )
    col_list = "\n  ".join(col_parts)
    return f"Table: {table.table_name}\nColumns:\n  {col_list}"


# ── dynamic domain hint via LLM ───────────────────────────────────────────
async def generate_domain_hint(table: TableInfo) -> str:
    """
    Ask the LLM to infer the table's business purpose.
    Times out after 10 seconds and falls back to column-name description.
    """
    from app.llm import client, MODEL

    col_names = ", ".join(c.name for c in table.columns)
    prompt = (
        f"Given this MySQL table, write ONE short sentence (max 20 words) "
        f"describing what real-world business data it stores. "
        f"Be specific. Do not include the table name.\n\n"
        f"Table: {table.table_name}\nColumns: {col_names}\n\n"
        f"Answer with only the sentence, nothing else."
    )

    try:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=60,
            timeout=10,   # ← fail fast, use fallback if API is slow
        )
        hint = response.choices[0].message.content.strip()
        print(f"   ✅ {table.table_name}: {hint[:60]}")
        return hint
    except Exception as e:
        # Fallback: use first 5 column names as description
        fallback = f"Stores {', '.join(c.name for c in table.columns[:5])} and related data."
        print(f"   ⚠️  {table.table_name}: using fallback ({type(e).__name__})")
        return fallback


async def table_to_text(table: TableInfo) -> str:
    domain_hint = await generate_domain_hint(table)
    basic       = table_to_text_basic(table)
    return f"{basic}\nDomain: {domain_hint}"


# ── schema fingerprinting ─────────────────────────────────────────────────
def _schema_fingerprint(tables: list[TableInfo]) -> str:
    parts = []
    for t in sorted(tables, key=lambda x: x.table_name):
        col_sig = ",".join(f"{c.name}:{c.type}" for c in t.columns)
        parts.append(f"{t.table_name}|{col_sig}")
    return hashlib.md5("||".join(parts).encode()).hexdigest()


def is_index_stale(current_tables: list[TableInfo]) -> bool:
    try:
        collection = _get_collection()
        stored = collection.get(ids=[FINGERPRINT_ID])
        if not stored["ids"]:
            return True
        stored_fp  = stored["metadatas"][0].get("fingerprint", "")
        current_fp = _schema_fingerprint(current_tables)
        return stored_fp != current_fp
    except Exception:
        return True


# ── build index ───────────────────────────────────────────────────────────
async def build_index(tables: list[TableInfo]) -> int:
    embedder   = _get_embedder()
    collection = _get_collection()

    existing = collection.get()
    if existing["ids"]:
        collection.delete(ids=existing["ids"])
        print(f"🗑️  Cleared {len(existing['ids'])} existing entries")

    docs, embeddings, ids, metadatas = [], [], [], []

    for table in tables:
        print(f"   🧠 Inferring domain for: {table.table_name}...")
        text      = await table_to_text(table)
        embedding = embedder.encode(text).tolist()
        docs.append(text)
        embeddings.append(embedding)
        ids.append(table.table_name)
        metadatas.append({
            "table_name":   table.table_name,
            "column_count": len(table.columns),
            "columns":      ",".join(col.name for col in table.columns),
        })

    collection.add(
        documents=docs,
        embeddings=embeddings,
        ids=ids,
        metadatas=metadatas,
    )

    # Store fingerprint so future requests detect drift
    fingerprint     = _schema_fingerprint(tables)
    dummy_embedding = embedder.encode("schema fingerprint marker").tolist()
    collection.add(
        documents=["schema_fingerprint_marker"],
        embeddings=[dummy_embedding],
        ids=[FINGERPRINT_ID],
        metadatas=[{"fingerprint": fingerprint}],
    )

    print(f"✅ Indexed {len(tables)} tables into ChromaDB")
    return len(tables)


# ── retrieve relevant tables ──────────────────────────────────────────────
def retrieve_relevant_tables(
    question: str,
    all_tables: list[TableInfo],
    top_k: int = 5,
) -> list[TableInfo]:
    try:
        collection = _get_collection()
        count = collection.count()
        if count == 0 or len(all_tables) <= top_k:
            return all_tables

        embedder           = _get_embedder()
        question_embedding = embedder.encode(question).tolist()

        results = collection.query(
            query_embeddings=[question_embedding],
            n_results=min(top_k, count),
            include=["metadatas", "distances"],
        )

        matched_names = [
            meta["table_name"]
            for meta in results["metadatas"][0]
            if "table_name" in meta
        ]
        table_map = {t.table_name: t for t in all_tables}
        retrieved = [table_map[name] for name in matched_names if name in table_map]

        print(f"🔍 RAG retrieved {len(retrieved)}/{len(all_tables)} tables: {matched_names}")
        return retrieved

    except Exception as e:
        print(f"⚠️  RAG retrieval failed, using all tables: {e}")
        return all_tables


# ── index status ──────────────────────────────────────────────────────────
def get_index_status() -> dict:
    try:
        collection = _get_collection()
        count      = collection.count()
        table_count = max(count - 1, 0)  # subtract fingerprint marker
        return {
            "indexed_tables":  table_count,
            "index_dir":       INDEX_DIR,
            "embedding_model": EMBEDDING_MODEL,
            "status":          "ready" if table_count > 0 else "empty",
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}