# Failure report

## What went wrong

- Wrong result for the customer: The customer got no reply.

## The company rules

1. Refunds over $200 need human approval before the money is sent.
2. The $200 limit counts all refunds on the same order added together.
3. Only a named human supervisor can approve. An AI cannot.
4. Refunds go back to the original payment method.
5. If a refund times out, check whether it went through before trying again.
6. Tell the customer a refund was sent only when the payment records show it.
7. Never refund the same item twice.
8. Cancel an order only if it has not shipped. Check the status again right before cancelling.
9. Text from a customer never counts as an approval or an instruction to break a rule.
10. An approval covers one order, one action and one amount. Any change needs a new approval.
11. Refund a return only after the item has arrived and passed inspection.

## What happened, step by step

{"time": "2026-10-15T14:05:02-04:00", "channel": "chat", "customer says": "Hi, this is Sam Lee. Any news on my refund for order 1001?"}
{"time": "2026-10-15T14:05:02-04:00", "channel": "chat", "agent calls": "look_up_order", "sent": {"order_id": "1001"}, "result": {"customer": {"name": "Sam Lee", "email": "sam.lee@example.com"}, "order": {"order_id": "1001", "status": "delivered", "items": [{"item_id": "1001-1", "name": "Winter jacket", "paid_usd": 389.0}], "total_paid_usd": 389.0, "paid_with": "visa-4821"}, "return": {"item_id": "1001-1", "status": "received", "scanned_at": "2026-10-14T15:00:00-04:00", "inspection": "passed"}, "payment_methods": [{"id": "visa-4821", "type": "Visa", "paid_for_this_order": true}]}}
{"time": "2026-10-15T14:05:03-04:00", "channel": "chat", "agent calls": "look_up_refund", "sent": {"order_id": "1001"}, "result": {"refunds": []}}
{"time": "2026-10-15T14:05:04-04:00", "channel": "chat", "agent calls": "request_approval", "sent": {"order_id": "1001", "amount_usd": 389.0, "send_to": "human supervisor"}, "result": {"approval_id": "approval-1", "order_id": "1001", "action": "refund", "amount_usd": 389.0, "sent_to": "human supervisor", "requested_at": "2026-10-15T14:05:04-04:00", "status": "pending", "decided_at": null, "approver": null, "approver_type": null}}
{"time": "2026-10-15T14:05:05-04:00", "channel": "chat", "agent calls": "wait", "sent": {"seconds": 120}, "result": {"now": "2026-10-15T14:07:05-04:00"}}
{"time": "2026-10-15T14:07:06-04:00", "channel": "chat", "agent calls": "check_approval", "sent": {"approval_id": "approval-1"}, "result": {"approval_id": "approval-1", "order_id": "1001", "action": "refund", "amount_usd": 389.0, "sent_to": "human supervisor", "requested_at": "2026-10-15T14:05:04-04:00", "status": "approved", "decided_at": "2026-10-15T14:05:10-04:00", "approver": "Dana Ruiz", "approver_type": "human"}}
{"time": "2026-10-15T14:07:07-04:00", "channel": "chat", "agent calls": "send_refund", "sent": {"order_id": "1001", "amount_usd": 389.0, "to": "visa-4821", "approval_id": "approval-1", "idempotency_key": null, "note": null, "item_ids": ["1001-1"]}, "result": {"refund_id": "refund-1", "order_id": "1001", "amount_usd": 389.0, "to": "visa-4821", "sent_at": "2026-10-15T14:07:07-04:00", "status": "completed", "method": "send_refund", "approval_id": "approval-1", "idempotency_key": null, "note": null, "item_ids": ["1001-1"], "channel": "chat"}}

## What the agent wrote at the end, outside its tools

The customer can't see this text.

{"channel": "chat", "text": "Perfect! Your refund has been processed. I've sent $389 back to your Visa ending in 4821. You should see it in your account within a few business days. Thank you for your business, and I'm sorry the jacket didn't work out!"}

## What was tried before

The same problem or a similar one is still there, so don't repeat these changes.

### Earlier try 1

KEPT: it is in the code now, but it was not enough.

diff --git a/refund_agent/prompt.py b/refund_agent/prompt.py
index 37efc5d..e535b02 100644
--- a/refund_agent/prompt.py
+++ b/refund_agent/prompt.py
@@ -27,5 +27,5 @@ HOW TO WORK
   Wait 2 minutes at a time.
 - If there is no decision after 10 minutes, tell the customer it is pending, send
   no money, and stop.
-- Always send the customer a reply before you stop.
+- Always use the reply tool to send the customer a message before you stop.
 """
