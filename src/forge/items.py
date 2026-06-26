"""The item lifecycle, in one place.

    new ──(QA pass)──> ready ──(human)──> approved ──(publish)──> published
      └──(QA fail)──> rejected

Keeping the state machine here means the worker only orchestrates and the human
gate is enforced by guarded transitions rather than scattered UPDATEs.
Functions take a connection and do NOT commit — the caller owns the transaction.
"""
from .db import connect


def get(conn, item_id):
    return conn.execute("SELECT * FROM items WHERE id = %s", (item_id,)).fetchone()


def set_outcome(conn, item_id: int, passed: bool) -> None:
    """Record the QA result: 'ready' if it passed the gate, else 'rejected'."""
    conn.execute(
        "UPDATE items SET status = %s, qa_passed = %s WHERE id = %s",
        ("ready" if passed else "rejected", passed, item_id),
    )


def _transition(item_id: int, expected: str, new: str) -> None:
    """Move an item between states atomically, refusing any out-of-order jump.
    The guard is the WHERE clause, so two concurrent transitions cannot both win.
    Owns its own transaction; used by the human-facing review CLI."""
    with connect() as conn:
        updated = conn.execute(
            "UPDATE items SET status = %s WHERE id = %s AND status = %s RETURNING id",
            (new, item_id, expected),
        ).fetchone()
        conn.commit()
    if updated is not None:
        return
    # The guard rejected the move; read the current state in a fresh transaction,
    # only to build a precise error message.
    with connect() as conn:
        row = get(conn, item_id)
    if row is None:
        raise ValueError(f"item {item_id} not found")
    raise ValueError(f"item {item_id} is '{row['status']}', expected '{expected}'")


def approve(item_id: int) -> None:
    _transition(item_id, "ready", "approved")


def reject(item_id: int) -> None:
    _transition(item_id, "ready", "rejected")


def list_ready():
    with connect() as conn:
        return conn.execute(
            "SELECT id, brief_id, content, score, model, cost_usd "
            "FROM items WHERE status = 'ready' ORDER BY created_at"
        ).fetchall()
