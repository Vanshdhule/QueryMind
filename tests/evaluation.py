"""
QueryMind — 55-Query Comprehensive Benchmark
Run: python tests/evaluation.py

Tests natural language questions covering:
- Simple SELECT, WHERE, JOINs (2-table, 3-table)
- Aggregations, Subqueries, Date filtering
- INSERT / UPDATE / DELETE
- ORDER BY / LIMIT

Also validates dry-run preview works for each query.
"""

import httpx
import time
import json
from datetime import datetime

API_BASE = "http://localhost:8000"

TEST_CASES = [
    # ── Simple SELECT (5) ─────────────────────────────────────────────────
    {"q": "Show all users",                                                          "type": "SELECT", "category": "simple"},
    {"q": "Show all products",                                                       "type": "SELECT", "category": "simple"},
    {"q": "Show all orders",                                                         "type": "SELECT", "category": "simple"},
    {"q": "List all departments",                                                    "type": "SELECT", "category": "simple"},
    {"q": "Show all coupons",                                                        "type": "SELECT", "category": "simple"},

    # ── WHERE clause filtering (8) ────────────────────────────────────────
    {"q": "Show all users from India",                                               "type": "SELECT", "category": "where"},
    {"q": "Show products with price above 30000",                                    "type": "SELECT", "category": "where"},
    {"q": "Show orders with status paid",                                            "type": "SELECT", "category": "where"},
    {"q": "Show products with stock under 10",                                       "type": "SELECT", "category": "where"},
    {"q": "Show users with pro plan",                                                "type": "SELECT", "category": "where"},
    {"q": "Show support tickets with high priority",                                 "type": "SELECT", "category": "where"},
    {"q": "Show active coupons",                                                     "type": "SELECT", "category": "where"},
    {"q": "Show employees with salary above 70000",                                  "type": "SELECT", "category": "where"},

    # ── JOINs - 2 table (8) ──────────────────────────────────────────────
    {"q": "Show each order with the customer name who placed it",                    "type": "SELECT", "category": "join"},
    {"q": "Show each employee with their department name",                           "type": "SELECT", "category": "join"},
    {"q": "Show each review with the product name it belongs to",                   "type": "SELECT", "category": "join"},
    {"q": "Show each shipping address with the user name",                          "type": "SELECT", "category": "join"},
    {"q": "Show each support ticket with the user who created it",                  "type": "SELECT", "category": "join"},
    {"q": "Show each product with its category name",                               "type": "SELECT", "category": "join"},
    {"q": "Show each support message with the ticket subject",                      "type": "SELECT", "category": "join"},
    {"q": "Show each order with the product name purchased",                        "type": "SELECT", "category": "join"},

    # ── JOINs - 3 table / complex (4) ────────────────────────────────────
    {"q": "Show user name, order total, and product name for each order",           "type": "SELECT", "category": "join_complex"},
    {"q": "Show employee name, department name, and salary for Engineering",        "type": "SELECT", "category": "join_complex"},
    {"q": "Show ticket subject, user name, and all messages for ticket 1",          "type": "SELECT", "category": "join_complex"},
    {"q": "Show product name, category name, and average rating for each product",  "type": "SELECT", "category": "join_complex"},

    # ── Aggregations (10) ─────────────────────────────────────────────────
    {"q": "How many users are there",                                                "type": "SELECT", "category": "aggregation"},
    {"q": "What is the total revenue from paid orders",                             "type": "SELECT", "category": "aggregation"},
    {"q": "What is the average order value",                                        "type": "SELECT", "category": "aggregation"},
    {"q": "How many orders has each user placed",                                   "type": "SELECT", "category": "aggregation"},
    {"q": "Show average rating for each product",                                   "type": "SELECT", "category": "aggregation"},
    {"q": "How many employees are in each department",                              "type": "SELECT", "category": "aggregation"},
    {"q": "What is the total salary expense by department",                         "type": "SELECT", "category": "aggregation"},
    {"q": "How many support tickets are open",                                      "type": "SELECT", "category": "aggregation"},
    {"q": "What is the maximum product price",                                      "type": "SELECT", "category": "aggregation"},
    {"q": "Count how many reviews each product has received",                       "type": "SELECT", "category": "aggregation"},

    # ── ORDER BY / LIMIT (5) ─────────────────────────────────────────────
    {"q": "Top 3 products by price",                                                "type": "SELECT", "category": "order_limit"},
    {"q": "Show the 5 most recent orders",                                          "type": "SELECT", "category": "order_limit"},
    {"q": "Show the most expensive product",                                        "type": "SELECT", "category": "order_limit"},
    {"q": "Show top 5 highest paid employees",                                      "type": "SELECT", "category": "order_limit"},
    {"q": "Show the 3 most recent support tickets",                                 "type": "SELECT", "category": "order_limit"},

    # ── Subqueries (4) ────────────────────────────────────────────────────
    {"q": "Show users who have never placed an order",                              "type": "SELECT", "category": "subquery"},
    {"q": "Show products that have never been reviewed",                            "type": "SELECT", "category": "subquery"},
    {"q": "Show users who have placed more than one order",                         "type": "SELECT", "category": "subquery"},
    {"q": "Show departments that have more than 1 employee",                        "type": "SELECT", "category": "subquery"},

    # ── Date filtering (3) ────────────────────────────────────────────────
    {"q": "Show orders placed in the last 30 days",                                 "type": "SELECT", "category": "date"},
    {"q": "Show employees hired before 2023",                                       "type": "SELECT", "category": "date"},
    {"q": "Show email campaigns sent in June 2026",                                 "type": "SELECT", "category": "date"},

    # ── INSERT (3) ────────────────────────────────────────────────────────
    {"q": "Insert a new product called Keyboard Pro priced at 3999 in Accessories with stock 25", "type": "INSERT", "category": "insert"},
    {"q": "Insert a new category called Books with description physical and digital books",        "type": "INSERT", "category": "insert"},
    {"q": "Insert a new coupon code FLASH15 with 15 percent discount valid until 2026-12-31",     "type": "INSERT", "category": "insert"},

    # ── UPDATE (3) ────────────────────────────────────────────────────────
    {"q": "Update the stock of Keyboard Pro to 50",                                 "type": "UPDATE", "category": "update"},
    {"q": "Update all free plan users from UAE to pro plan",                        "type": "UPDATE", "category": "update"},
    {"q": "Update support ticket 2 status to resolved",                             "type": "UPDATE", "category": "update"},

    # ── DELETE (2) ────────────────────────────────────────────────────────
    {"q": "Delete all cancelled orders",                                            "type": "DELETE", "category": "delete"},
    {"q": "Delete the coupon code FLASH15",                                         "type": "DELETE", "category": "delete"},
]


def generate_sql(question: str) -> dict:
    r = httpx.post(f"{API_BASE}/generate", json={"question": question}, timeout=60)
    return r.json()


def dry_run_sql(sql: str) -> dict:
    r = httpx.post(f"{API_BASE}/dryrun", json={"sql": sql, "result_limit": 5}, timeout=30)
    return r.json()


def execute_sql(sql: str) -> dict:
    r = httpx.post(f"{API_BASE}/execute", json={"sql": sql, "result_limit": 10}, timeout=60)
    return r.json()


def run_evaluation():
    print("\n" + "═" * 70)
    print("  QueryMind — 55-QUERY COMPREHENSIVE BENCHMARK")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 70)

    results        = []
    passed         = 0
    type_correct   = 0
    dryrun_passed  = 0
    total          = len(TEST_CASES)
    category_stats = {}

    for i, test in enumerate(TEST_CASES, 1):
        question      = test["q"]
        expected_type = test["type"]
        category      = test["category"]

        category_stats.setdefault(category, {"total": 0, "passed": 0, "dryrun_passed": 0})
        category_stats[category]["total"] += 1

        print(f"\n[{i:02d}/{total}] ({category}) {question[:55]}")

        # ── Step 1: Generate ─────────────────────────────────────────────
        try:
            gen = generate_sql(question)
            if "detail" in gen:
                raise Exception(gen["detail"])
            sql         = gen.get("sql", "")
            query_type  = gen.get("query_type", "?")
            gen_latency = gen.get("latency_ms", 0)
        except Exception as e:
            print(f"  ❌ GENERATE FAILED: {e}")
            results.append({
                "question": question, "category": category,
                "expected_type": expected_type, "generated_type": None,
                "sql": None, "type_match": False,
                "dryrun_ok": False, "success": False,
                "error": str(e), "latency_ms": 0,
            })
            continue

        type_match = query_type.upper() == expected_type.upper()
        if type_match:
            type_correct += 1

        print(f"  Type : {query_type} {'✅' if type_match else '⚠️  expected ' + expected_type}")
        print(f"  SQL  : {sql[:75]}{'...' if len(sql) > 75 else ''}")

        # ── Step 2: Dry Run ──────────────────────────────────────────────
        dryrun_ok = False
        try:
            dry = dry_run_sql(sql)
            preview_available = dry.get("preview_available", False)
            preview_rows      = dry.get("preview_row_count")
            description       = dry.get("preview_description", "")

            if preview_available:
                dryrun_ok = True
                dryrun_passed += 1
                category_stats[category]["dryrun_passed"] += 1
                print(f"  Dry  : ✅ preview available — {preview_rows} rows | {description[:50]}")
            else:
                print(f"  Dry  : ⚠️  preview not available — {description[:60]}")
        except Exception as e:
            print(f"  Dry  : ❌ dryrun failed: {e}")

        # ── Step 3: Execute ──────────────────────────────────────────────
        try:
            exe = execute_sql(sql)
            if "detail" in exe:
                raise Exception(exe["detail"])
            row_count     = exe.get("row_count", 0)
            exec_latency  = exe.get("latency_ms", 0)
            total_latency = round(gen_latency + exec_latency, 1)
            retried       = exe.get("retried", False)

            print(f"  Exec : ✅ {row_count} rows in {total_latency}ms{'  🔧 auto-fixed' if retried else ''}")
            passed += 1
            category_stats[category]["passed"] += 1

            results.append({
                "question": question, "category": category,
                "expected_type": expected_type, "generated_type": query_type,
                "sql": sql, "type_match": type_match,
                "dryrun_ok": dryrun_ok, "success": True,
                "error": None, "latency_ms": total_latency,
                "retried": retried,
            })

        except Exception as e:
            print(f"  Exec : ❌ {e}")
            results.append({
                "question": question, "category": category,
                "expected_type": expected_type, "generated_type": query_type,
                "sql": sql, "type_match": type_match,
                "dryrun_ok": dryrun_ok, "success": False,
                "error": str(e), "latency_ms": gen_latency,
            })

        time.sleep(0.3)

    # ── Summary ───────────────────────────────────────────────────────────
    accuracy      = round((passed / total) * 100, 1)
    type_accuracy = round((type_correct / total) * 100, 1)
    dryrun_pct    = round((dryrun_passed / total) * 100, 1)
    avg_latency   = round(
        sum(r["latency_ms"] for r in results if r["latency_ms"]) / max(len(results), 1), 1
    )

    print("\n" + "═" * 70)
    print("  OVERALL RESULTS")
    print("═" * 70)
    print(f"  Execution Accuracy  : {passed}/{total} = {accuracy}%")
    print(f"  Query Type Accuracy : {type_correct}/{total} = {type_accuracy}%")
    print(f"  Dry-Run Coverage    : {dryrun_passed}/{total} = {dryrun_pct}%")
    print(f"  Avg Latency         : {avg_latency}ms")

    print("\n" + "─" * 70)
    print(f"  {'Category':<15} {'Exec':>8} {'Dry-Run':>10} {'Accuracy':>10}")
    print("─" * 70)
    for cat, stats in category_stats.items():
        pct    = round((stats["passed"] / stats["total"]) * 100, 1)
        dr_pct = round((stats["dryrun_passed"] / stats["total"]) * 100, 1)
        bar    = "█" * int(pct / 5)
        print(f"  {cat:<15} {stats['passed']:>2}/{stats['total']:<2}  {dr_pct:>7.1f}%  {pct:>8.1f}%  {bar}")
    print("═" * 70)

    failed = [r for r in results if not r["success"]]
    if failed:
        print(f"\n  ❌ FAILED CASES ({len(failed)}):")
        for f in failed:
            print(f"  • [{f['category']}] {f['question'][:50]}")
            print(f"    Error: {f['error']}")

    dryrun_failed = [r for r in results if not r["dryrun_ok"]]
    if dryrun_failed:
        print(f"\n  ⚠️  DRY-RUN PREVIEW UNAVAILABLE ({len(dryrun_failed)}):")
        for f in dryrun_failed:
            print(f"  • [{f['category']}] {f['question'][:50]}")

    # Save full results
    output = {
        "timestamp": datetime.now().isoformat(),
        "summary": {
            "total": total, "passed": passed, "failed": total - passed,
            "execution_accuracy_pct": accuracy,
            "type_accuracy_pct": type_accuracy,
            "dryrun_coverage_pct": dryrun_pct,
            "avg_latency_ms": avg_latency,
        },
        "category_stats": category_stats,
        "results": results,
    }

    filename = f"eval50_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(f"tests/{filename}", "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n  📄 Full results saved to tests/{filename}")
    print("\n  ✍️  Resume bullets:")
    print(f"  • Achieved {accuracy}% execution accuracy on 55-query benchmark")
    print(f"    spanning JOINs, aggregations, subqueries, and CRUD operations")
    print(f"  • Dry-run preview coverage: {dryrun_pct}% of queries")
    print("═" * 70 + "\n")

    return output


if __name__ == "__main__":
    run_evaluation()