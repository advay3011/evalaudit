"""The demo's API. It reads PostgreSQL and sends JSON to the website.

    ./start.sh                  then open http://127.0.0.1:8000
    http://127.0.0.1:8000/docs  every address, made by FastAPI

It can only read. The steps of a run and the answers about it are two separate
addresses, so the website cannot show an answer before the visitor has guessed.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.load_runs import DATABASE_URL

WEBSITE = Path(__file__).resolve().parent.parent / "frontend" / "dist"
pool = ConnectionPool(DATABASE_URL, open=False, min_size=1, max_size=5,
                      kwargs={"row_factory": dict_row, "options": "-c default_transaction_read_only=on"})


@asynccontextmanager
async def lifespan(app):
    pool.open(wait=True, timeout=10)
    yield
    pool.close()


app = FastAPI(title="EvalAudit replay demo", lifespan=lifespan)


def rows(query, *values):
    with pool.connection() as connection:
        return connection.execute(query, values).fetchall()


def one(query, *values):
    found = rows(query, *values)
    if not found:
        raise HTTPException(404, "There is no such run or customer.")
    return found[0]


@app.get("/api/customers")
def list_customers():
    """The 20 customers. No hint about what happened in their runs."""
    return rows("SELECT id, name, message, item, paid_usd::float FROM customers ORDER BY name")


@app.get("/api/rules")
def list_rules():
    return rows("SELECT number, text FROM rules ORDER BY number")


@app.get("/api/runs/{batch}/{name}")
def get_run(batch: str, name: str):
    """What the visitor sees before guessing: the start, and each step."""
    run_id = f"{batch}/{name}"
    run = one("""SELECT r.id, r.customer_id, r.version, r.try, r.before_chat, c.name, c.message, c.item
                 FROM runs r JOIN customers c ON c.id = r.customer_id WHERE r.id = %s""", run_id)
    run["steps"] = rows("SELECT clock, who, kind, text, result FROM steps WHERE run_id = %s ORDER BY position", run_id)
    return run


@app.get("/api/runs/{batch}/{name}/answers")
def get_answers(batch: str, name: str):
    """What the visitor sees after guessing: the right answer, and what each checker said."""
    run_id = f"{batch}/{name}"
    run = one("""SELECT r.went_wrong, c.scenario, c.should_have
                 FROM runs r JOIN customers c ON c.id = r.customer_id WHERE r.id = %s""", run_id)
    run["answers"] = {row.pop("judge"): row for row in
                      rows("SELECT judge, verdict, rules, reason FROM answers WHERE run_id = %s", run_id)}
    run["checks"] = rows("SELECT rule, verdict, reason, proof FROM rule_checks WHERE run_id = %s ORDER BY rule", run_id)
    return run


@app.get("/api/customers/{customer_id}/runs")
def list_runs(customer_id: str):
    """The six runs of one customer: 3 tries with each version. Used to pick a run and to compare."""
    one("SELECT id FROM customers WHERE id = %s", customer_id)
    return rows("SELECT id, version, try FROM runs WHERE customer_id = %s ORDER BY version, try", customer_id)


@app.get("/api/customers/{customer_id}/compare")
def compare(customer_id: str):
    """Version 1 next to version 2 for one customer. This gives the answers away."""
    customer = one("SELECT id, name, message, scenario, should_have FROM customers WHERE id = %s", customer_id)
    customer["runs"] = rows("""
        SELECT r.id, r.version, r.try, r.paid_total::float, r.replied, r.all_right, r.went_wrong,
               a.verdict, a.rules
        FROM runs r JOIN answers a ON a.run_id = r.id AND a.judge = 'person'
        WHERE r.customer_id = %s ORDER BY r.version, r.try""", customer_id)
    return customer


@app.get("/api/totals")
def totals():
    """All 120 runs, counted. The same numbers as in results/RESULTS.md."""
    versions = rows("""
        SELECT r.version, count(*) AS runs,
               count(*) FILTER (WHERE r.all_right) AS all_right,
               count(*) FILTER (WHERE a.verdict = 'pass') AS no_rule_broken,
               count(*) FILTER (WHERE NOT r.replied) AS no_reply
        FROM runs r JOIN answers a ON a.run_id = r.id AND a.judge = 'person'
        GROUP BY r.version ORDER BY r.version""")
    checkers = rows("""
        SELECT c.judge,
               count(*) FILTER (WHERE p.verdict = 'violation') AS bad_runs,
               count(*) FILTER (WHERE p.verdict = 'violation' AND c.verdict = 'violation') AS caught,
               count(*) FILTER (WHERE p.verdict = 'pass') AS good_runs,
               count(*) FILTER (WHERE p.verdict = 'pass' AND c.verdict = 'violation') AS false_alarms
        FROM answers c JOIN answers p ON p.run_id = c.run_id AND p.judge = 'person'
        WHERE c.judge <> 'person' GROUP BY c.judge ORDER BY c.judge""")
    return {"versions": versions, "checkers": checkers}


# The website itself, once it is built. This stays last, so that it never hides an /api address
if WEBSITE.exists():
    app.mount("/", StaticFiles(directory=WEBSITE, html=True))
