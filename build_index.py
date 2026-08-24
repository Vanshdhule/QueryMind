# build_index.py

"""
Run this once to build the ChromaDB vector index from your MySQL schema.
Run again whenever your database schema changes.

Domain hints are generated dynamically by the LLM — works on any schema.
Falls back to column names if LLM is unavailable.

Usage:
    python build_index.py
"""

import sys
import os
import asyncio
import traceback

sys.path.insert(0, os.path.dirname(__file__))

from app.database import get_schema, test_connection
from app.rag import build_index

EXCLUDED_TABLES = {"query_logs"}


async def main():
    print("\n" + "═" * 55)
    print("  QueryMind — Schema RAG Index Builder")
    print("  (domain hints inferred dynamically by LLM)")
    print("═" * 55)

    print("\n🔌 Connecting to MySQL...")
    if not test_connection():
        print("❌ MySQL connection failed — check your .env file")
        sys.exit(1)
    print("✅ MySQL connected")

    print("\n📋 Fetching schema from INFORMATION_SCHEMA...")
    try:
        all_tables = get_schema()
    except Exception as e:
        print(f"❌ Schema fetch failed: {e}")
        traceback.print_exc()
        sys.exit(1)

    tables   = [t for t in all_tables if t.table_name not in EXCLUDED_TABLES]
    excluded = [t.table_name for t in all_tables if t.table_name in EXCLUDED_TABLES]

    print(f"   Found {len(all_tables)} total tables")
    if excluded:
        print(f"   Excluding internal tables: {excluded}")
    print(f"   Indexing {len(tables)} business tables: {[t.table_name for t in tables]}")

    print("\n🧠 Generating domain hints + building index...")
    try:
        count = await build_index(tables)
    except Exception as e:
        print(f"❌ Index build failed: {e}")
        traceback.print_exc()
        sys.exit(1)

    print("\n" + "═" * 55)
    print(f"  ✅ Done! {count} tables indexed")
    print(f"  📁 Index saved to: ./schema_index/")
    print(f"  🔍 RAG pipeline ready")
    print("═" * 55 + "\n")


if __name__ == "__main__":
    asyncio.run(main())