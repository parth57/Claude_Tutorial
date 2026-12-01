"""Tests for Step 7: Add Expense (spec: .claude/specs/07-add-expense.md)."""
import database.db as db
from database.queries import insert_expense

CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]

VALID = {"amount": "50.0", "category": "Food", "date": "2026-03-20", "description": "Lunch"}


def _expense_rows(user_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT amount, category, date, description FROM expenses "
            "WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()
    finally:
        conn.close()


def _count(user_id):
    return len(_expense_rows(user_id))


# ------------------------------------------------------------------ #
# Unit tests: insert_expense                                          #
# ------------------------------------------------------------------ #

def test_insert_expense_inserts_row(demo_user_id):
    before = _count(demo_user_id)
    new_id = insert_expense(demo_user_id, 50.0, "Food", "2026-03-20", "Lunch")

    assert isinstance(new_id, int)
    rows = _expense_rows(demo_user_id)
    assert len(rows) == before + 1
    last = rows[-1]
    assert (last["amount"], last["category"], last["date"], last["description"]) == (
        50.0, "Food", "2026-03-20", "Lunch",
    )


def test_insert_expense_with_no_description_stores_null(demo_user_id):
    insert_expense(demo_user_id, 75.5, "Transport", "2026-03-21", None)
    assert _expense_rows(demo_user_id)[-1]["description"] is None


# ------------------------------------------------------------------ #
# Route tests: logged out                                             #
# ------------------------------------------------------------------ #

def test_get_logged_out_redirects_to_login(client):
    r = client.get("/expenses/add")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


def test_post_logged_out_redirects_and_inserts_nothing(client, demo_user_id):
    before = _count(demo_user_id)
    r = client.post("/expenses/add", data=VALID)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")
    assert _count(demo_user_id) == before


# ------------------------------------------------------------------ #
# Route tests: logged in                                              #
# ------------------------------------------------------------------ #

def test_get_logged_in_shows_form(auth_client):
    r = auth_client.get("/expenses/add")
    assert r.status_code == 200
    html = r.data.decode()
    assert "<form" in html
    assert 'method="POST"' in html
    assert '<select id="category" name="category"' in html
    for c in CATEGORIES:
        assert f'<option value="{c}"' in html
    assert 'name="amount"' in html
    assert 'name="date"' in html
    assert 'name="description"' in html


def test_post_valid_redirects_to_profile_and_inserts(auth_client, demo_user_id):
    before = _count(demo_user_id)
    r = auth_client.post("/expenses/add", data=VALID)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")

    rows = _expense_rows(demo_user_id)
    assert len(rows) == before + 1
    last = rows[-1]
    assert (last["amount"], last["category"], last["date"], last["description"]) == (
        50.0, "Food", "2026-03-20", "Lunch",
    )


def test_post_without_description_saves_null(auth_client, demo_user_id):
    r = auth_client.post("/expenses/add", data={**VALID, "description": "   "})
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")
    assert _expense_rows(demo_user_id)[-1]["description"] is None


def _assert_rejected(auth_client, demo_user_id, data, message):
    before = _count(demo_user_id)
    r = auth_client.post("/expenses/add", data=data)
    assert r.status_code == 200
    html = r.data.decode()
    assert 'role="alert"' in html
    assert message in html
    assert _count(demo_user_id) == before
    return html


def test_post_missing_amount(auth_client, demo_user_id):
    data = {k: v for k, v in VALID.items() if k != "amount"}
    _assert_rejected(auth_client, demo_user_id, data, "Please enter a valid amount.")


def test_post_zero_amount(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "amount": "0"},
                     "Amount must be greater than 0.")


def test_post_negative_amount(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "amount": "-5"},
                     "Amount must be greater than 0.")


def test_post_non_numeric_amount(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "amount": "abc"},
                     "Please enter a valid amount.")


def test_post_nan_amount(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "amount": "nan"},
                     "Please enter a valid amount.")


def test_post_invalid_category(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "category": "Crypto"},
                     "Please choose a valid category.")


def test_post_invalid_date(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "date": "2026-13-45"},
                     "Please enter a valid date.")


def test_post_description_too_long(auth_client, demo_user_id):
    _assert_rejected(auth_client, demo_user_id, {**VALID, "description": "x" * 201},
                     "Description must be 200 characters or fewer.")


def test_rejected_form_keeps_submitted_values(auth_client, demo_user_id):
    html = _assert_rejected(
        auth_client, demo_user_id,
        {**VALID, "amount": "0", "category": "Bills", "description": "Electricity"},
        "Amount must be greater than 0.",
    )
    assert 'value="Electricity"' in html
    assert '<option value="Bills" selected' in html
    assert 'value="2026-03-20"' in html


# ------------------------------------------------------------------ #
# Navigation                                                          #
# ------------------------------------------------------------------ #

def test_profile_has_add_expense_button(auth_client):
    html = auth_client.get("/profile").data.decode()
    assert 'href="/expenses/add"' in html
    assert "Add Expense" in html


def test_navbar_add_expense_link_only_when_logged_in(client, auth_client):
    # auth_client logs in on the shared test client, so check logged-out first
    # with a fresh logout.
    auth_client.get("/logout")
    assert "Add Expense" not in client.get("/").data.decode()

    auth_client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    html = auth_client.get("/expenses/add").data.decode()
    assert 'aria-current="page">Add Expense</a>' in html
