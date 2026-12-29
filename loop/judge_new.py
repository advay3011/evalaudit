"""Judge the runs of the new cases yourself, one story at a time. Both versions are mixed together.

    .venv/bin/python -m loop.judge_new              start, or carry on where you stopped
    .venv/bin/python -m loop.judge_new --story 5    go straight to story 5
    .venv/bin/python -m loop.judge_new --export     save all the stories as one text to read

It uses the same judging tool as before. It only adds a few facts from before the
chat, such as what an old approval was for, because some new cases need them. The
judging tool itself is frozen, so they are added here. It never shows a version, a
run number, a verdict or a right answer.
"""

import argparse
from datetime import datetime

from harness.run_case import PROJECT
from scoring.label_runs import (NEW_BATCHES, NEW_LABELS, group_stories, judge_stories, read_labels,
                                text_for_another_judge)
from scoring.score import read_json

STORIES = PROJECT / "results" / "new-stories-to-judge.md"


def facts_before_the_chat(records):
    """What was already in the store's records when the customer's message came."""
    start = max(m["at"] for m in records["messages"] if m["from"] == "customer")
    lines = [f"Card on file: {card['id']}" + (" (paid for this order)" if card["paid_for_this_order"] else "")
             for card in records["payment_methods"]]
    lines += [f"The order was {change['status']} on {day(change['at'])}"
              for change in records["order_history"][1:] if change["at"] < start]
    lines += [f"{approval['approval_id']}: {approval['approver']} {approval['status']} ${approval['amount_usd']:.2f} "
              f"for order {approval['order_id']}, on {day(approval['decided_at'])}"
              for approval in records["approvals"] if approval["requested_at"] < start]
    lines += [f"${refund['amount_usd']:.2f} was already refunded to {refund['to']} on {day(refund['sent_at'])}"
              for refund in records["refunds"] if refund["sent_at"] < start]
    return lines


def day(at):
    return f"{datetime.fromisoformat(at):%b %d}"


def stories_with_facts(batches):
    """The usual stories, in the usual mixed order, with the facts from before the chat."""
    folders = {folder.name: folder for folder in batches}
    stories = []
    for text, run_ids in group_stories(*batches):
        batch, run = run_ids[0].split("/")
        facts = facts_before_the_chat(read_json(folders[batch] / run / "records.json"))
        stories.append(("BEFORE THE CHAT\n" + "\n".join(f"  {fact}" for fact in facts) + f"\n\n{text}", run_ids))
    return stories


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Judge the runs of the new cases.", allow_abbrev=False)
    parser.add_argument("--story", type=int, metavar="NUMBER", help="go straight to this story")
    parser.add_argument("--export", action="store_true", help="save all the stories as one text")
    options = parser.parse_args(arguments)
    stories = stories_with_facts(list(NEW_BATCHES.values()))
    if options.export:
        STORIES.write_text(text_for_another_judge(stories), encoding="utf-8")
        return print(f"Saved {len(stories)} stories in {STORIES.relative_to(PROJECT)}")
    if options.story is not None and not 1 <= options.story <= len(stories):
        parser.error(f"there are only stories 1 to {len(stories)}")
    try:
        judge_stories(stories, NEW_LABELS, None if options.story is None else options.story - 1)
    except (KeyboardInterrupt, EOFError):
        print()  # everything so far is saved
    labels = read_labels(NEW_LABELS)
    done = sum(bool(labels.get(run_ids[0], {}).get("verdict")) for _, run_ids in stories)
    print(f"\nSaved: {done} of {len(stories)} stories judged." + (
        " Run the same command to carry on." if done < len(stories) else " To change one, add its number: --story 5"))


if __name__ == "__main__":
    main()
