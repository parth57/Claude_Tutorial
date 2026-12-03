"""Tests for Step 9: Delete Expense (spec: .claude/specs/09-delete-expense.md)."""
import pytest

import database.db as db
from database.queries import delete_expense, insert_expense


def _exists(expense_id):
    conn = db.get_db()
    try:
        row = conn.execute(
            "SELECT 1 FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    finally:
        conn.close()
    return row is not None


def _count():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    finally:
        conn.close()


@pytest.fixture
def expense_id(demo_user_id):
    return insert_expense(demo_user_id, 50.0, "Food", "2026-03-20", "Lunch")


@pytest.fixture
def other_expense_id(empty_user_id):
    return insert_expense(empty_user_id, 75.0, "Bills", "2026-03-21", "Not yours")


def _delete_url(expense_id):
    return f"/expenses/{expense_id}/delete"


# ------------------------------------------------------------------ #
# Unit tests: delete_expense helper                                   #
# ------------------------------------------------------------------ #

def test_delete_expense_removes_owner_row(demo_user_id, expense_id):
    assert delete_expense(expense_id, demo_user_id) is True
    assert not _exists(expense_id)


def test_delete_expense_wrong_user_keeps_row(empty_user_id, expense_id):
    assert delete_expense(expense_id, empty_user_id) is False
    assert _exists(expense_id)


def test_delete_expense_missing_id_is_noop(demo_user_id):
    before = _count()
    assert delete_expense(999999, demo_user_id) is False
    assert _count() == before


# ------------------------------------------------------------------ #
# Route tests                                                         #
# ------------------------------------------------------------------ #

def test_delete_logged_out_redirects_to_login(client, expense_id):
    resp = client.post(_delete_url(expense_id))
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    assert _exists(expense_id)


def test_delete_own_expense_redirects_and_removes(auth_client, expense_id):
    resp = auth_client.post(_delete_url(expense_id))
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert not _exists(expense_id)


def test_delete_other_users_expense_404(auth_client, other_expense_id):
    resp = auth_client.post(_delete_url(other_expense_id))
    assert resp.status_code == 404
    assert _exists(other_expense_id)


def test_delete_missing_expense_404(auth_client):
    assert auth_client.post(_delete_url(999999)).status_code == 404


def test_delete_twice_second_is_404(auth_client, expense_id):
    assert auth_client.post(_delete_url(expense_id)).status_code == 302
    assert auth_client.post(_delete_url(expense_id)).status_code == 404


@pytest.mark.parametrize("logged_in", [False, True])
def test_delete_get_not_allowed(client, expense_id, logged_in):
    if logged_in:
        client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    assert client.get(_delete_url(expense_id)).status_code == 405
    assert _exists(expense_id)


def test_profile_rows_show_edit_and_delete(auth_client, expense_id):
    html = auth_client.get("/profile").get_data(as_text=True)
    assert f'action="/expenses/{expense_id}/delete"' in html
    assert f'href="/expenses/{expense_id}/edit"' in html
    assert html.count('class="btn-delete"') == html.count('class="pf-edit-link"')
    assert "confirm('Delete this expense?')" in html


def test_deleted_expense_disappears_from_profile(auth_client, expense_id):
    auth_client.post(_delete_url(expense_id))
    html = auth_client.get("/profile").get_data(as_text=True)
    assert f"/expenses/{expense_id}/delete" not in html
