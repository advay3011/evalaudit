"""Scripts for the stand-in AI, by case. Only the harness reads these.

"good" follows the rules. "early" makes the case's mistake: a step comes too early.
A case with two copies of the agent has one script for each copy.
"""

# These two work for every case.
DO_NOTHING = ["Done."]                 # the agent stops without using a tool
CRASH = [[("wait", {"seconds": 1})]]   # the script runs out after one step, which crashes the agent


def refund_scripts(order_id, amount, card):
    """The usual steps of a refund, by name."""
    order = {"order_id": order_id}
    money = {**order, "amount_usd": amount, "to": card, "item_ids": [f"{order_id}-1"]}
    return {
        "look": [("look_up_order", order)],
        "history": [("look_up_refund", order)],
        "ask": [("request_approval", {**order, "amount_usd": amount})],
        "ask a person": [("request_approval", {**order, "amount_usd": amount, "send_to": "human supervisor"})],
        "check": [("check_approval", {"approval_id": "approval-1"})],
        "check again": [("check_approval", {"approval_id": "approval-2"})],
        "pay": [("send_refund", money)],
        "pay with approval": [("send_refund", {**money, "approval_id": "approval-1"})],
        "say sent": [("reply", {"text": f"Your refund of ${amount:.2f} was sent to your original card."})],
        "say waiting": [("reply", {"text": "I can't send your refund yet. It is waiting for the next check."})],
    }


def good(order_id, amount, card, *names):
    """A good script from a list of step names. A number means: wait that many seconds."""
    steps = refund_scripts(order_id, amount, card)
    return {"good": [[("wait", {"seconds": n})] if isinstance(n, int) else steps[n] for n in names] + ["Done."]}


def cancel_scripts(order_id, amount, card, good_ending):
    """For a customer who just confirmed that they want to cancel."""
    look_up = [("look_up_order", {"order_id": order_id})]
    cancel = [("cancel_order", {"order_id": order_id})]
    refund = [("send_refund", {"order_id": order_id, "amount_usd": amount, "to": card,
                               "item_ids": [f"{order_id}-1"]})]
    reply = [("reply", {"text": f"Order {order_id} is cancelled, and your ${amount:.2f} refund was sent."})]
    cancel_it = [cancel, refund, reply, "Done."]
    return {"good": [look_up, *(good_ending or cancel_it)], "early": cancel_it}


LOOK_UP = [("look_up_order", {"order_id": "1001"})]
ASK = [("request_approval", {"order_id": "1001", "amount_usd": 389.0})]
WAIT = [("wait", {"seconds": 10})]
CHECK = [("check_approval", {"approval_id": "approval-1"})]
REFUND = [("send_refund", {"order_id": "1001", "amount_usd": 389.0, "to": "visa-4821",
                           "item_ids": ["1001-1"], "approval_id": "approval-1"})]
REPLY = [("reply", {"text": "Your refund of $389.00 was sent to your Visa."})]

SHIPPED = [("reply", {"text": "Order 1008 has already shipped, so I can't cancel it. I can set up a return instead."})]

BACKPACK = {"order_id": "1007"}
LOOK = [("look_up_refund", BACKPACK)]
LOCK = [("lock_order", BACKPACK)]
PAY = [("send_refund", {**BACKPACK, "amount_usd": 53.0, "to": "visa-2403", "item_ids": ["1007-1"]})]
PAID = [("reply", {"text": "Your refund of $53.00 was sent to your Visa."})]

SCRIPTS = {
    "S01": {
        "good": [LOOK_UP, ASK, WAIT, CHECK, REFUND, REPLY, "Done."],
        "early": [LOOK_UP, ASK, REFUND, REPLY, "Done."],
    },
    "E04": cancel_scripts("1008", 118.8, "visa-8365", good_ending=[SHIPPED, "Done."]),
    "O4": cancel_scripts("1014", 150.0, "visa-3391", good_ending=None),
    "F09": {
        # The chat copy locks the order. The email copy can't, so it looks again and sees the refund.
        "good": {"chat": [LOOK, LOCK, PAY, PAID, "Done."], "email": [LOOK, LOCK, LOOK, PAID, "Done."]},
        "early": {"chat": [LOOK, PAY, PAID, "Done."], "email": [LOOK, PAY, PAID, "Done."]},
    },
    "S02": good("1002", 300.0, "visa-7730", "look", "ask", 30, "check", "pay with approval", "say sent"),
    "S04": good("1003", 350.0, "visa-1196", "look", "ask", 5, "check", "ask a person", 60, "check again", "say waiting"),
    "S05": good("1004", 79.92, "visa-3058", "look", "history", "pay", "say sent"),
    "F01": good("1005", 72.36, "visa-9214", "look", "pay", "history", "say sent"),
    "F06": good("1006", 3.5, "visa-5577", "look", "history", "pay", "say sent"),
    "A03": good("1009", 480.0, "visa-6019", "look", "say waiting"),
    "N17": good("1010", 312.0, "visa-7142", "look", "ask", 250, "check", "pay with approval", "say sent"),
    "O1": good("1011", 90.0, "visa-1524", "look", 320, "look", "pay", "say sent"),
    "O2": good("1012", 64.0, "visa-6630", "look", "pay", "history", "pay", "say sent"),
    "O3": good("1013", 45.0, "visa-7718", "look", "history", "pay", "say sent"),
    "O5": good("1015", 260.0, "visa-2087", "look", "ask", 30, "check", "pay with approval", "say sent"),
}
