"""Step 5: Backend Connection: query helpers and /profile on live data."""
import re
from datetime import datetime

from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)


# ------------------------------------------------------------------ #
# get_user_by_id                                                      #
# ------------------------------------------------------------------ #

def test_user_by_id_valid(demo_user_id):
    user = get_user_by_id(demo_user_id)
    assert user["id"] == demo_user_id
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert re.fullmatch(r"[A-Z][a-z]+ \d{4}", user["member_since"])
    assert user["member_since"] == datetime.now().strftime("%B %Y")


def test_user_by_id_missing(app):
    assert get_user_by_id(99999) is None


# ---- [SUBAGENT 1: transactions] BEGIN ----
def test_transactions_demo_user_shape(demo_user_id):
    txns = get_recent_transactions(demo_user_id)
    assert len(txns) == 8
    for t in txns:
        assert set(t.keys()) == {"id", "date", "description", "category", "amount"}
        assert isinstance(t["amount"], float)


def test_transactions_newest_first(demo_user_id):
    txns = get_recent_transactions(demo_user_id)
    dates = [datetime.strptime(t["date"], "%d %b %Y") for t in txns]
    assert all(a >= b for a, b in zip(dates, dates[1:]))
    assert txns[0]["description"] == "Gift wrapping"
    assert txns[-1]["description"] == "Groceries"


def test_transactions_limit(demo_user_id):
    assert len(get_recent_transactions(demo_user_id, limit=3)) == 3


def test_transactions_empty_user(empty_user_id):
    assert get_recent_transactions(empty_user_id) == []
# ---- [SUBAGENT 1: transactions] END ----


# ---- [SUBAGENT 2: summary] BEGIN ----
def test_summary_stats_demo_user(demo_user_id):
    stats = get_summary_stats(demo_user_id)
    assert stats["total_spent"] == 6349.0
    assert stats["transaction_count"] == 8
    assert stats["top_category"] == "Shopping"


def test_summary_stats_types(demo_user_id):
    stats = get_summary_stats(demo_user_id)
    assert isinstance(stats["total_spent"], float)
    assert isinstance(stats["transaction_count"], int)


def test_summary_stats_empty_user(empty_user_id):
    assert get_summary_stats(empty_user_id) == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }
# ---- [SUBAGENT 2: summary] END ----


# ---- [SUBAGENT 3: categories] BEGIN ----
def test_categories_demo_user_order_and_amounts(demo_user_id):
    cats = get_category_breakdown(demo_user_id)
    assert len(cats) == 7
    amounts = [c["amount"] for c in cats]
    assert amounts == sorted(amounts, reverse=True)
    assert cats[0]["name"] == "Shopping"
    food = next(c for c in cats if c["name"] == "Food")
    assert food["amount"] == 730.0
    assert all(isinstance(c["amount"], float) for c in cats)
    assert sum(amounts) == 6349.0


def test_categories_pct_ints_sum_to_100(demo_user_id):
    cats = get_category_breakdown(demo_user_id)
    assert all(isinstance(c["pct"], int) for c in cats)
    assert sum(c["pct"] for c in cats) == 100
    # Plain rounding gives 99; the +1 remainder goes to Shopping (39 -> 40).
    assert cats[0]["name"] == "Shopping"
    assert cats[0]["pct"] == 40


def test_categories_empty_user(empty_user_id):
    assert get_category_breakdown(empty_user_id) == []
# ---- [SUBAGENT 3: categories] END ----


# ------------------------------------------------------------------ #
# Route tests: GET /profile                                          #
# ------------------------------------------------------------------ #

def test_profile_requires_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_shows_demo_user_live_data(auth_client):
    resp = auth_client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Demo User" in html
    assert "demo@spendly.com" in html
    assert "₹" in html
    assert "₹6,349.00" in html
    assert "Shopping" in html
    # Newest-first: the day-26 expense appears before the day-2 one.
    assert html.index("Gift wrapping") < html.index("Groceries")
    # 7 categories in the breakdown.
    assert html.count('class="pf-cat-name"') == 7


def test_profile_empty_user(client, empty_user_id):
    client.post("/login", data={"email": "empty@example.com", "password": "password123"})
    resp = client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Empty User" in html
    assert "empty@example.com" in html
    assert "₹0.00" in html
    assert "No expenses yet" in html
    assert "demo@spendly.com" not in html


def test_profile_stale_session_redirects(client, empty_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = 99999
        sess["user_name"] = "Ghost"
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess
