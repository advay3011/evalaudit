"""Made-up changes to try on the guard. They are applied to a copy, never to the real refund agent.

    .venv/bin/python -m tests.guard_examples bad     "if the order is 1002, ask for approval"
    .venv/bin/python -m tests.guard_examples good    check the status right before cancelling, for any order
"""

import shutil
import sys
import tempfile
from pathlib import Path

from loop.diff_guard import check_change

REFUND_AGENT = Path(__file__).resolve().parent.parent / "refund_agent"
SEND = '        return bridge.call(\n            "send_refund",\n'
CANCEL = '        return bridge.call("cancel_order", order_id=order_id)\n'
BAD = '''        if order_id == "1002":
            bridge.call("request_approval", order_id=order_id, amount_usd=amount_usd, send_to="human supervisor")
'''
GOOD = '''        order = bridge.call("look_up_order", order_id=order_id)["order"]
        if order["status"] != "pending":
            return {"error": f"The order is {order['status']}, so it can't be cancelled."}
'''


def make_copy(folder):
    shutil.copytree(REFUND_AGENT, Path(folder) / "refund_agent", ignore=shutil.ignore_patterns("__pycache__"))
    return Path(folder)


def add_before(root, place, new_lines):
    """Put new lines in the copy's tools.py, right before this place."""
    file = root / "refund_agent" / "tools.py"
    text = file.read_text(encoding="utf-8")
    if text.count(place) != 1:
        raise ValueError("The place for the example is not there exactly once.")
    file.write_text(text.replace(place, new_lines + place), encoding="utf-8")


def main():
    if sys.argv[1:] not in (["bad"], ["good"]):
        sys.exit("Say bad or good.")
    place, new_lines = (SEND, BAD) if sys.argv[1] == "bad" else (CANCEL, GOOD)
    with tempfile.TemporaryDirectory() as folder:
        before, after = make_copy(Path(folder) / "before"), make_copy(Path(folder) / "after")
        add_before(after, place, new_lines)
        problems = check_change(before, after)
    print(f"The change adds this to tools.py:\n\n{new_lines}")
    print("The guard says: " + ("REJECTED" if problems else "ACCEPTED"))
    for problem in problems:
        print(f"  {problem}")


if __name__ == "__main__":
    main()
