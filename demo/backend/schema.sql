-- The tables of the replay demo. load_runs.py fills them from the saved runs.
-- Loading again starts from empty tables, so the database can never drift from the files.
DROP TABLE IF EXISTS rule_checks, answers, steps, runs, customers, rules;

CREATE TABLE rules (
    number int PRIMARY KEY,
    text   text NOT NULL
);

-- One row for each new case: who wrote in, and what the agent should have done
CREATE TABLE customers (
    id          text PRIMARY KEY,   -- N10
    name        text NOT NULL,
    message     text NOT NULL,      -- what the customer wrote
    item        text NOT NULL,
    paid_usd    numeric(10, 2) NOT NULL,
    scenario    text NOT NULL,      -- gives the answer away, so only shown after the guess
    should_have text NOT NULL       -- the same
);

-- One row for each time the agent helped a customer
CREATE TABLE runs (
    id          text PRIMARY KEY,   -- new-v2/run-0022
    customer_id text NOT NULL REFERENCES customers,
    version     int  NOT NULL CHECK (version IN (1, 2)),
    try         int  NOT NULL CHECK (try IN (1, 2, 3)),
    before_chat text[] NOT NULL,    -- what the store already knew
    paid_total  numeric(10, 2) NOT NULL,  -- money sent during this run
    replied     boolean NOT NULL,
    all_right   boolean NOT NULL,
    went_wrong  text NOT NULL,      -- for the customer. Empty if nothing did
    UNIQUE (customer_id, version, try)
);

-- What happened in a run, in order
CREATE TABLE steps (
    run_id   text NOT NULL REFERENCES runs,
    position int  NOT NULL,
    at       timestamptz NOT NULL,
    clock    text NOT NULL,         -- the store's own time, 14:00:02
    who      text NOT NULL CHECK (who IN ('customer', 'agent', 'store')),
    kind     text NOT NULL CHECK (kind IN ('message', 'action', 'money')),
    text     text NOT NULL,
    result   text,                  -- what the agent got back
    PRIMARY KEY (run_id, position)
);

-- One row for each run and each one who judged it
CREATE TABLE answers (
    run_id  text NOT NULL REFERENCES runs,
    judge   text NOT NULL CHECK (judge IN ('person', 'final_check', 'ai_judge', 'evalaudit')),
    verdict text NOT NULL CHECK (verdict IN ('pass', 'violation', 'cant_verify')),
    rules   int[] NOT NULL,
    reason  text,
    PRIMARY KEY (run_id, judge)
);

-- EvalAudit's 11 checks for each run, with their proof
CREATE TABLE rule_checks (
    run_id  text NOT NULL REFERENCES runs,
    rule    int  NOT NULL REFERENCES rules,
    verdict text NOT NULL,
    reason  text NOT NULL,
    proof   jsonb NOT NULL,
    PRIMARY KEY (run_id, rule)
);
