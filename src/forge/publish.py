"""Publishing — gated behind explicit human approval.

The company rule (README): nothing goes live or spends money without a person
approving it. So the worker never calls this; it is reachable only through the
review CLI, and only for an item a human has already moved to 'approved'.
"""
import logging

from .db import connect

log = logging.getLogger("forge")


class NotApprovedError(RuntimeError):
    """Raised when publish is attempted on an item lacking human approval."""


def publish(item_id: int) -> None:
    """Push an approved item live and start a paid validation.

    NOTE: a real adapter spends real money and changes the live store here; the
    stub only flips state. The approval gate is the load-bearing part.
    """
    with connect() as conn:
        # FOR UPDATE locks the row for the whole transaction, so the approval
        # check and the (real) spend cannot interleave with another publish.
        item = conn.execute(
            "SELECT * FROM items WHERE id = %s FOR UPDATE", (item_id,)
        ).fetchone()
        if item is None:
            raise ValueError(f"item {item_id} not found")
        if item["status"] != "approved":
            raise NotApprovedError(
                f"item {item_id} is '{item['status']}', not 'approved' — "
                "a human must approve it before it can go live"
            )
        # --- real spend / live-store mutation would happen here ---
        conn.execute(
            "UPDATE items SET status = 'published' WHERE id = %s", (item_id,)
        )
        conn.commit()
    log.info("published item=%s", item_id)
