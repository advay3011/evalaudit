"""Show how far the final test is: only counts, never a result or a version.

    .venv/bin/python -m loop.progress
"""

import time

from scoring.label_runs import NEW_BATCHES

TOTAL = 120


def finished():
    return sum(1 for folder in NEW_BATCHES.values() for _ in folder.glob("run-*/verdict.json"))


def judged():
    return sum(1 for folder in NEW_BATCHES.values() for _ in folder.glob("run-*/judge.json"))


def main():
    before = None
    while True:
        now = (finished(), judged())
        if now != before:
            print(f"{time.strftime('%H:%M:%S')}  Runs finished: {now[0]} of {TOTAL}.  Read by the AI judge: {now[1]} of {TOTAL}", flush=True)
            before = now
        if now == (TOTAL, TOTAL):
            return print("Finished. Nothing here shows a result.")
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
