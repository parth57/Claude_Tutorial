"""Tests for Step 8: Edit Expense (spec: .claude/specs/08-edit-expense.md)."""
import pytest

import database.db as db
from database.queries import (
    get_expense,
    get_recent_transactions,
    insert_expense,
    update_expense,
)

CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]

VALID = {
    "amount": "99.5",
    "category": "Bills",
    "date": "2026-03-25",
    "description": "Updated",
}


def _row(expense_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT amount, category, date, description FROM expenses WHERE id = ?",
            (expense_id,),
        ).fetchone()
    finally:
        conn.close()


@pytest.fixture
def expense_id(demo_user_id):
    return insert_expense(demo_user_id, 50.0, "Food", "2026-03-20", "Lunch")


def _edit_url(expense_id):
    return f"/expenses/{expense_id}/edit"


# ------------------------------------------------------------------ #
# Unit tests: query helpers                                           #
# ------------------------------------------------------------------ #

def test_get_expense_returns_dict_for_owner(demo_user_id, expense_id):
    exp = get_expense(expense_id, demo_user_id)
    assert exp == {
        "id": expense_id,
        "amount": 50.0,
        "category": "Food",
        "date": "2026-03-20",
        "description": "Lunch",
    }


def test_get_expense_none_for_other_user(empty_user_id, expense_id):
    assert get_expense(expense_id, empty_user_id) is None


def test_get_expense_none_for_missing_id(demo_user_id):
    assert get_expense(99999, demo_user_id) is None


def test_update_expense_updates_for_owner(demo_user_id, expense_id):
    assert update_expense(expense_id, demo_user_id, 10.0, "Health", "2026-04-01", None)
    row = _row(expense_id)
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        10.0, "Health", "2026-04-01", None,
    )


def test_update_expense_ignores_other_user(empty_user_id, expense_id):
    assert update_expense(expense_id, empty_user_id, 1.0, "Other", "2026-04-01", "x") is False
    row = _row(expense_id)
    assert (row["amount"], row["category"], row["description"]) == (50.0, "Food", "Lunch")


def test_recent_transactions_include_id(demo_user_id, expense_id):
    ids = [t["id"] for t in get_recent_transactions(demo_user_id, limit=50)]
    assert expense_id in ids


# ------------------------------------------------------------------ #
# Route tests: logged out                                             #
# ------------------------------------------------------------------ #

def test_get_logged_out_redirects_to_login(client, expense_id):
    resp = client.get(_edit_url(expense_id))
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_post_logged_out_redirects_and_does_not_change(client, expense_id):
    resp = client.post(_edit_url(expense_id), data=VALID)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert _row(expense_id)["amount"] == 50.0


# ------------------------------------------------------------------ #
# Route tests: GET                                                    #
# ------------------------------------------------------------------ #

def test_get_prefills_form(auth_client, expense_id):
    resp = auth_client.get(_edit_url(expense_id))
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "50.0" in body
    assert "2026-03-20" in body
    assert "Lunch" in body
    assert "<form" in body and 'method="POST"' in body
    for c in CATEGORIES:
        assert f'<option value="{c}"' in body
    assert '<option value="Food" selected' in body


def test_get_missing_id_404(auth_client):
    assert auth_client.get(_edit_url(99999)).status_code == 404


def test_get_other_users_expense_404(client, expense_id, empty_user_id):
    client.post("/login", data={"email": "empty@example.com", "password": "password123"})
    assert client.get(_edit_url(expense_id)).status_code == 404


# ------------------------------------------------------------------ #
# Route tests: POST success                                           #
# ------------------------------------------------------------------ #

def test_post_valid_updates_and_redirects(auth_client, expense_id):
    resp = auth_client.post(_edit_url(expense_id), data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    row = _row(expense_id)
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        99.5, "Bills", "2026-03-25", "Updated",
    )


def test_post_blank_description_stores_null(auth_client, expense_id):
    resp = auth_client.post(_edit_url(expense_id), data={**VALID, "description": "   "})
    assert resp.status_code == 302
    assert _row(expense_id)["description"] is None


# ------------------------------------------------------------------ #
# Route tests: POST validation errors                                 #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "override",
    [
        {"amount": ""},
        {"amount": "0"},
        {"amount": "-5"},
        {"amount": "abc"},
        {"amount": "nan"},
        {"amount": "inf"},
        {"category": "Nonsense"},
        {"category": ""},
        {"date": "not-a-date"},
        {"date": "2026-02-31"},
        {"description": "x" * 201},
    ],
)
def test_post_invalid_rerenders_with_error(auth_client, expense_id, override):
    data = {**VALID, **override}
    resp = auth_client.post(_edit_url(expense_id), data=data)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'role="alert"' in body
    # Row is untouched
    row = _row(expense_id)
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        50.0, "Food", "2026-03-20", "Lunch",
    )


def test_post_invalid_keeps_submitted_values(auth_client, expense_id):
    resp = auth_client.post(_edit_url(expense_id), data={**VALID, "amount": "0"})
    body = resp.get_data(as_text=True)
    assert "Updated" in body  # submitted description, not stored "Lunch"
    assert "2026-03-25" in body


def test_post_missing_id_404(auth_client):
    assert auth_client.post(_edit_url(99999), data=VALID).status_code == 404


def test_post_other_users_expense_404_and_unchanged(client, expense_id, empty_user_id):
    client.post("/login", data={"email": "empty@example.com", "password": "password123"})
    resp = client.post(_edit_url(expense_id), data=VALID)
    assert resp.status_code == 404
    assert _row(expense_id)["amount"] == 50.0


# ------------------------------------------------------------------ #
# Profile page link                                                   #
# ------------------------------------------------------------------ #

def test_profile_shows_edit_link(auth_client, expense_id):
    body = auth_client.get("/profile").get_data(as_text=True)
    assert _edit_url(expense_id) in body
