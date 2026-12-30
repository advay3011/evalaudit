# EvalAudit replay demo

Pick a customer, watch what the refund agent did, and guess if it broke a rule. Then see what EvalAudit, the AI judge and the final result check said, and compare version 1 with version 2.

It only replays the 120 saved runs of the new cases. It never calls an AI or AWS, and it is free to run.

## Start it

```bash
./start.sh
```

Then open http://127.0.0.1:8000. Press Ctrl+C to stop it.

The first start installs what is missing (about 500 MB). Everything goes in this folder: Node.js and PostgreSQL in `.tools`, Python packages in `.venv`, and the database in `.data`. Nothing else on the Mac changes. The setup script is for a Mac with an Apple chip.

## How it works

```
runs/ and results/  ->  PostgreSQL  ->  FastAPI  ->  React pages
    saved files         load_runs.py    main.py      frontend/src
```

| File | What it does |
|---|---|
| `backend/schema.sql` | The 6 tables |
| `backend/story.py` | Turns the store's records into short lines |
| `backend/load_runs.py` | Fills the tables from the saved runs. Every start does it again |
| `backend/main.py` | The addresses that the pages ask for data. They can only read |
| `frontend/src/Home.tsx` | The list of customers |
| `frontend/src/Replay.tsx` | The steps, the guess and the answers |
| `frontend/src/order.ts` | Which customer comes first, and which one is next |
| `frontend/src/Compare.tsx` | Version 1 next to version 2, for one customer |
| `frontend/src/Results.tsx` | The results of all 120 runs, and their limits |

The steps and the answers have separate addresses, and the page only asks for the answers after the guess.

## Test it

```bash
./database.sh start && .venv/bin/python -m unittest backend.test_demo
```

It checks every one of the 120 runs against `results/comparison-new.csv`.

## Before it goes online

The database has no password, which is only fine on this Mac. Online it needs one: `DATABASE_URL` tells the backend which database to use.
