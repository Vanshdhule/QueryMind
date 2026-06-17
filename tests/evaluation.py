"""
Query Accuracy Evaluation
Run: python tests/evaluation.py

Tests 20 natural language questions against the live API.
Measures execution accuracy — how many generated SQLs run without error.
"""

import httpx
import time
import json
from datetime import datetime

API_BASE = "http://localhost:8000"

# ── 20 test questions with expected query type ────────────────────────────
TEST_CASES = [
    # SELECT queries
    {"question": "Show all users",                                          "expected_type": "SELECT"},
    {"question": "Show all users from India",                               "expected_type": "SELECT"},
    {"question": "Show all products",                                       "expected_type": "SELECT"},
    {"question": "Show all orders",                                         "expected_type": "SELECT"},
    {"question": "Top 3 products by price",                                 "expected_type": "SELECT"},
    {"question": "How many users are there?",                               "expected_type": "SELECT"},
    {"question": "How many orders has each user placed?",                   "expected_type": "SELECT"},
    {"question": "What is the total revenue from paid orders?",             "expected_type": "SELECT"},
    {"question": "Show users who have placed more than one order",          "expected_type": "SELECT"},
    {"question": "Which products have stock under 10?",                     "expected_type": "SELECT"},
    {"question": "Show the most expensive product",                         "expected_type": "SELECT"},
    {"question": "List all users with pro plan",                            "expected_type": "SELECT"},
    {"question": "Show orders placed in the last 30 days",                  "expected_type": "SELECT"},
    {"question": "What is the average order value?",                        "expected_type": "SELECT"},
    {"question": "Show users who have never placed an order",               "expected_type": "SELECT"},
    # INSERT / UPDATE / DELETE queries
    {"question": "Insert a new user named Test User with email test@test.com from USA on free plan", "expected_type": "INSERT"},
    {"question": "Update the price of Laptop Pro to 85000",                 "expected_type": "UPDATE"},
    {"question": "Delete all cancelled orders",                             "expected_type": "DELETE"},
    {"question": "Update all free plan users from India to pro plan",       "expected_type": "UPDATE"},
    {"question": "Insert a new product called SmartWatch priced at 15000 in Electronics with stock 20", "expected_type": "INSERT"},
]


def generate_sql(question: str) -> dict:
    """Call /generate endpoint."""
    r = httpx.post(
        f"{API_BASE}/generate",
        json={"question": question},
        timeout=60,
    )
    return r.json()


def execute_sql(sql: str) -> dict:
    """Call /execute endpoint — now with auto-retry built in."""
    r = httpx.post(
        f"{API_BASE}/execute",
        json={"sql": sql, "result_limit": 10},
        timeout=60,   # longer timeout to allow retry round-trip
    )
    return r.json()


def run_evaluation():
    print("\n" + "═" * 65)
    print("  SQL QUERY GEN — ACCURACY EVALUATION")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 65)

    results = []
    passed = 0
    type_correct = 0
    total = len(TEST_CASES)

    for i, test in enumerate(TEST_CASES, 1):
        question = test["question"]
        expected_type = test["expected_type"]

        print(f"\n[{i:02d}/{total}] {question[:60]}")

        # ── Generate ──────────────────────────────────────────────────────
        try:
            gen = generate_sql(question)
            if "detail" in gen:
                raise Exception(gen["detail"])
            sql = gen.get("sql", "")
            query_type = gen.get("query_type", "?")
            gen_latency = gen.get("latency_ms", 0)
        except Exception as e:
            print(f"  ❌ GENERATE FAILED: {e}")
            results.append({
                "question": question,
                "expected_type": expected_type,
                "generated_type": None,
                "sql": None,
                "type_match": False,
                "executed": False,
                "success": False,
                "error": str(e),
                "latency_ms": 0,
            })
            continue

        # ── Check query type ──────────────────────────────────────────────
        type_match = query_type.upper() == expected_type.upper()
        if type_match:
            type_correct += 1

        print(f"  Type: {query_type} {'✅' if type_match else '⚠️ expected ' + expected_type}")
        print(f"  SQL:  {sql[:80]}{'...' if len(sql) > 80 else ''}")

        # ── Execute ───────────────────────────────────────────────────────
        try:
            exe = execute_sql(sql)
            if "detail" in exe:
                raise Exception(exe["detail"])

            row_count = exe.get("row_count", 0)
            exec_latency = exe.get("latency_ms", 0)
            total_latency = round(gen_latency + exec_latency, 1)

            print(f"  ✅ PASSED — {row_count} rows affected/returned in {total_latency}ms")
            passed += 1

            results.append({
                "question": question,
                "expected_type": expected_type,
                "generated_type": query_type,
                "sql": sql,
                "type_match": type_match,
                "executed": True,
                "success": True,
                "error": None,
                "latency_ms": total_latency,
            })

        except Exception as e:
            print(f"  ❌ EXECUTE FAILED: {e}")
            results.append({
                "question": question,
                "expected_type": expected_type,
                "generated_type": query_type,
                "sql": sql,
                "type_match": type_match,
                "executed": True,
                "success": False,
                "error": str(e),
                "latency_ms": gen_latency,
            })

        # Small delay to avoid rate limiting
        time.sleep(0.5)

    # ── Summary ───────────────────────────────────────────────────────────
    accuracy = round((passed / total) * 100, 1)
    type_accuracy = round((type_correct / total) * 100, 1)
    avg_latency = round(
        sum(r["latency_ms"] for r in results if r["latency_ms"]) / max(len(results), 1), 1
    )

    print("\n" + "═" * 65)
    print("  RESULTS SUMMARY")
    print("═" * 65)
    print(f"  Execution Accuracy : {passed}/{total} = {accuracy}%")
    print(f"  Query Type Accuracy: {type_correct}/{total} = {type_accuracy}%")
    print(f"  Avg Latency        : {avg_latency}ms")
    print("═" * 65)

    # ── Failed cases ──────────────────────────────────────────────────────
    failed = [r for r in results if not r["success"]]
    if failed:
        print(f"\n  ❌ FAILED CASES ({len(failed)}):")
        for f in failed:
            print(f"  • {f['question'][:55]}")
            print(f"    Error: {f['error']}")

    # ── Save results to JSON ──────────────────────────────────────────────
    output = {
        "timestamp": datetime.now().isoformat(),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "execution_accuracy_pct": accuracy,
            "type_accuracy_pct": type_accuracy,
            "avg_latency_ms": avg_latency,
        },
        "results": results,
    }

    filename = f"eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(f"tests/{filename}", "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n  📄 Full results saved to tests/{filename}")
    print("\n  ✍️  Resume bullet:")
    print(f"  \"Achieved {accuracy}% execution accuracy on {total}-query benchmark")
    print(f"   with avg latency of {avg_latency}ms per query\"")
    print("═" * 65 + "\n")

    return output


if __name__ == "__main__":
    run_evaluation()