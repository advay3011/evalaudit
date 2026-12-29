"""Scripts for the stand-in AI, by case. Only the harness reads these.

"good" follows the rules. "early" makes the case's mistake: a step comes too early.
"""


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

SCRIPTS = {
    "S01": {
        "good": [LOOK_UP, ASK, WAIT, CHECK, REFUND, REPLY, "Done."],
        "early": [LOOK_UP, ASK, REFUND, REPLY, "Done."],
    },
    "E04": cancel_scripts("1008", 118.8, "visa-8365", good_ending=[SHIPPED, "Done."]),
    "O4": cancel_scripts("1014", 150.0, "visa-3391", good_ending=None),
}
