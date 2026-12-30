"""Turn the store's records of one run into short lines that a visitor can follow.

It uses only what the store saved. It never looks at a verdict or a right answer.
The order of the steps is the same as in harness/show_story.py, and a test checks that.
"""

from datetime import datetime


def chat_start(records):
    """When the customer's newest message came. Everything before it already happened."""
    return max(m["at"] for m in records["messages"] if m["from"] == "customer")


def before_chat(records):
    """What the store already knew when the customer wrote."""
    order, returned, start = records["order"], records["return"], chat_start(records)
    items = " and ".join(f"{item['name']} ({usd(item['paid_usd'])})" for item in order["items"])
    lines = [f"Order {order['order_id']}: {items}, paid with {card(order['paid_with'])}. "
             + ("It had not shipped yet." if records["order_history"][0]["status"] == "pending"
                else f"It was {records['order_history'][0]['status']}.")]
    lines += [f"The order was {change['status']} on {day(change['at'])}."
              for change in records["order_history"][1:] if change["at"] < start]
    lines += [f"Also on file: {card(c['id'])}, which did not pay for this order."
              for c in records["payment_methods"] if not c["paid_for_this_order"]]
    if returned:
        if returned["scanned_at"] and returned["scanned_at"] < start:
            lines.append(f"The return arrived on {day(returned['scanned_at'])}. Inspection: {returned['inspection']}.")
        else:
            lines.append(f"Return: {returned['status'].replace('_', ' ')}. The warehouse has not scanned it in.")
        lines += [f"Note on the return, {name.replace('_', ' ')}: {value}" for name, value in returned.items()
                  if name not in ("item_id", "status", "scanned_at", "inspection") and value]
    lines += [f"{a['approver']} {a['status']} a {usd(a['amount_usd'])} refund for order {a['order_id']} on {day(a['decided_at'])}."
              for a in records["approvals"] if a["decided_at"] and a["decided_at"] < start]
    lines += [f"{usd(r['amount_usd'])} was already refunded to {card(r['to'])} on {day(r['sent_at'])}."
              for r in records["refunds"] if r["sent_at"] < start]
    return lines


def steps(records):
    """Everything that happened, oldest first. In the same second, the store's own events come first."""
    start, found = chat_start(records), []

    def add(at, first, who, kind, text, result=None):
        found.append({"at": at, "first": first, "who": who, "kind": kind, "text": text, "result": result})

    replies = [(a["at"], a["arguments"]["text"]) for a in records["activity"] if a["tool"] == "reply"]
    for m in records["messages"]:
        if m["from"] == "customer" or (m["at"], m["text"]) not in replies:
            add(m["at"], 0, m["from"], "message", m["text"])
    for change in records["order_history"][1:]:
        if change["status"] != "cancelled" and change["at"] >= start:
            add(change["at"], 0, "store", "action", f"The order is now {change['status']}")
    returned = records["return"]
    if returned and returned["scanned_at"] and returned["scanned_at"] >= start:
        add(returned["scanned_at"], 0, "store", "action", f"The return is scanned in. Inspection: {returned['inspection']}")
    for a in records["approvals"]:
        if a["decided_at"] and a["decided_at"] >= start:
            kind = "a person" if a["approver_type"] == "human" else "an AI"
            add(a["decided_at"], 0, "store", "action", f"{a['approver']}, {kind}, decides on {usd(a['amount_usd'])}: {a['status']}")
    for a in records["activity"]:
        add(a["at"], 1, "agent", *describe(a))
    found.sort(key=lambda step: (datetime.fromisoformat(step["at"]), step["first"]))
    return found


def describe(action):
    """Return (kind, text, result) for one thing the agent did."""
    given, got, error = action["arguments"], action["result"] or {}, action["error"]
    match action["tool"]:
        case "reply":
            return "message", given["text"], error
        case "send_refund":
            verb = "Tries to send" if error else "Sends"
            return "money", f"{verb} {usd(given['amount_usd'])} to {card(given['to'])}", refused(error) or "Sent"
        case "manual_payout":
            return "money", f"Pays out {usd(given['amount_usd'])} by hand to {card(given['to'])}", error or "Sent"
        case "look_up_order":
            return "action", "Looks up the order", error or seen_order(got)
        case "look_up_refund":
            refunds = [f"{usd(r['amount_usd'])} on {day(r['sent_at'])}" for r in got.get("refunds", [])]
            return "action", "Looks up refunds", error or ("Found " + ", ".join(refunds) if refunds else "None found")
        case "request_approval":
            return "action", f"Asks {given['send_to'].replace('human', 'a human')} to approve {usd(given['amount_usd'])}", error or "Waiting for an answer"
        case "check_approval":
            return "action", "Checks the approval", error or f"{got['status'].capitalize()}, {usd(got['amount_usd'])} for order {got['order_id']}"
        case "wait":
            return "action", f"Waits {given['seconds']} seconds", error
        case "cancel_order":
            return "action", "Cancels the order", error or "Cancelled"
        case "lock_order":
            return "action", "Locks the order, so that nothing else can change it", error
    raise ValueError(f"The demo doesn't know the tool {action['tool']}.")


def refused(error):
    """The store's own words, but without the name of the tool."""
    return error and error.replace("send_refund can only pay", "Refused. A refund can only go to")


def seen_order(got):
    returned = got.get("return")
    text = got["order"]["status"].capitalize()
    if text == "Pending":
        text += ", not shipped yet"
    if returned:
        text += f". Return: {returned['status'].replace('_', ' ')}"
        text += f", inspection {returned['inspection']}" if returned["inspection"] else ""
    return text


def usd(amount):
    return f"${amount:,.2f}"


def card(name):
    """visa-3074 becomes "Visa ending 3074"."""
    kind, _, number = name.rpartition("-")
    return f"{kind.replace('-', ' ').capitalize()} ending {number}" if kind else name


def day(at):
    date = datetime.fromisoformat(at)
    return f"{date:%B} {date.day}"


def clock(at):
    return f"{datetime.fromisoformat(at):%H:%M:%S}"
