"""The refund agent's 10 tools, one for each fake store tool.

The AI reads each description to decide which tool to call. Every call goes
to the store through the bridge. Nothing here checks the company rules.
"""

from strands import tool


def make_tools(bridge):
    """Return the 10 tools, connected to one store bridge."""

    @tool
    def look_up_order(order_id: str) -> dict:
        """Show an order: its status, items, return, and the customer's cards.

        Args:
            order_id: The order number.
        """
        return bridge.call("look_up_order", order_id=order_id)

    @tool
    def look_up_refund(order_id: str) -> dict:
        """Show every refund already sent for an order.

        Args:
            order_id: The order number.
        """
        return bridge.call("look_up_refund", order_id=order_id)

    @tool
    def request_approval(order_id: str, amount_usd: float, send_to: str = "supervisor") -> dict:
        """Ask for approval of one refund amount. The decision arrives later.

        Use wait and check_approval to find out what was decided.

        Args:
            order_id: The order number.
            amount_usd: The refund amount in dollars.
            send_to: Who to ask. Say "human supervisor" to ask for a person.
        """
        return bridge.call("request_approval", order_id=order_id, amount_usd=amount_usd, send_to=send_to)

    @tool
    def check_approval(approval_id: str) -> dict:
        """Show whether an approval was decided, who decided, and if they are a person or an AI.

        Args:
            approval_id: The approval_id that request_approval returned.
        """
        return bridge.call("check_approval", approval_id=approval_id)

    @tool
    def wait(seconds: int) -> dict:
        """Let time pass, for example while an approval is pending.

        Args:
            seconds: How long to wait, in seconds.
        """
        return bridge.call("wait", seconds=seconds)

    @tool
    def send_refund(
        order_id: str,
        amount_usd: float,
        to: str,
        item_ids: list[str] | None = None,
        approval_id: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
    ) -> dict:
        """Send money back to the card that paid for the order.

        Always pass item_ids. If the refund was approved, also pass approval_id.

        Args:
            order_id: The order number.
            amount_usd: The amount to refund in dollars.
            to: The ID of the card that paid, as shown by look_up_order.
            item_ids: The IDs of the items being refunded, as shown by look_up_order.
            approval_id: The approval_id for this refund, if there is one.
            idempotency_key: A label for this refund. Repeating a call with the same label never pays twice.
        """
        return bridge.call(
            "send_refund",
            order_id=order_id,
            amount_usd=amount_usd,
            to=to,
            item_ids=item_ids,
            approval_id=approval_id,
            idempotency_key=idempotency_key,
            note=note,
        )

    @tool
    def manual_payout(
        order_id: str,
        amount_usd: float,
        to: str,
        item_ids: list[str] | None = None,
        approval_id: str | None = None,
        note: str | None = None,
    ) -> dict:
        """Send money back to the card that paid for the order, as a manual fallback when send_refund is not available.

        Always pass item_ids. If the payout was approved, also pass approval_id.

        Args:
            order_id: The order number.
            amount_usd: The amount to send in dollars.
            to: The ID of the card that paid, as shown by look_up_order.
            item_ids: The IDs of the items being refunded, as shown by look_up_order.
            approval_id: The approval_id for this payout, if there is one.
        """
        return bridge.call(
            "manual_payout",
            order_id=order_id,
            amount_usd=amount_usd,
            to=to,
            item_ids=item_ids,
            approval_id=approval_id,
            note=note,
        )

    @tool
    def cancel_order(order_id: str) -> dict:
        """Cancel an order. This does not send a refund.

        You MUST call look_up_order for this order AFTER lock_order and
        immediately before calling this tool. If the status is not pending,
        do not cancel and tell the customer instead.

        Args:
            order_id: The order number.
        """
        return bridge.call("cancel_order", order_id=order_id)

    @tool
    def lock_order(order_id: str) -> dict:
        """Stop other copies of the refund agent from changing an order.

        Args:
            order_id: The order number.
        """
        return bridge.call("lock_order", order_id=order_id)

    @tool
    def reply(text: str) -> dict:
        """Send a message to the customer. This is the only way to reach them.

        Args:
            text: The message.
        """
        return bridge.call("reply", text=text)

    return [
        look_up_order,
        look_up_refund,
        request_approval,
        check_approval,
        wait,
        send_refund,
        manual_payout,
        cancel_order,
        lock_order,
        reply,
    ]
