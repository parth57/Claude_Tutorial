"""Read-only query helpers for the profile page.

Pure data access: no Flask imports. Every helper opens its own connection
through get_db() and closes it before returning.
"""
from datetime import datetime

from database.db import get_db


def get_user_by_id(user_id):
    """Return {"id", "name", "email", "member_since"} for this user, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    created = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "member_since": created.strftime("%B %Y"),
    }


# ---- [SUBAGENT 1: transactions] BEGIN ----
def get_recent_transactions(user_id, limit=10):
    """Return up to `limit` of this user's expenses, newest first.

    Each item is {"date", "description", "category", "amount"}, with date
    formatted for display (e.g. "26 Nov 2026").
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT date, description, category, amount FROM expenses "
            "WHERE user_id = ? ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    finally:
        conn.close()

    return [
        {
            "date": datetime.strptime(row["date"], "%Y-%m-%d").strftime("%d %b %Y"),
            "description": row["description"] or "",
            "category": row["category"],
            "amount": float(row["amount"]),
        }
        for row in rows
    ]
# ---- [SUBAGENT 1: transactions] END ----


# ---- [SUBAGENT 2: summary] BEGIN ----
def get_summary_stats(user_id):
    """Return {"total_spent", "transaction_count", "top_category"} for this user.

    A user with no expenses gets 0, 0 and "—".
    """
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total_spent, "
            "COUNT(*) AS transaction_count "
            "FROM expenses WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ? "
            "GROUP BY category ORDER BY SUM(amount) DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    return {
        "total_spent": float(totals["total_spent"]),
        "transaction_count": int(totals["transaction_count"]),
        "top_category": top["category"] if top else "—",
    }
# ---- [SUBAGENT 2: summary] END ----


# ---- [SUBAGENT 3: categories] BEGIN ----
def get_category_breakdown(user_id):
    """Return [{"name", "amount", "pct"}] per category, largest first.

    pct values are ints that always sum to exactly 100; any rounding
    remainder is added to the largest category. Returns [] if no expenses.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses "
            "WHERE user_id = ? GROUP BY category ORDER BY total DESC",
            (user_id,),
        ).fetchall()
    finally:
        conn.close()

    grand_total = sum(row["total"] for row in rows)
    if not rows or grand_total <= 0:
        return []

    categories = [
        {
            "name": row["category"],
            "amount": float(row["total"]),
            "pct": int(round(row["total"] / grand_total * 100)),
        }
        for row in rows
    ]
    categories[0]["pct"] += 100 - sum(c["pct"] for c in categories)
    return categories
# ---- [SUBAGENT 3: categories] END ----
