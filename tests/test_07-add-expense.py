"""Spec-driven tests for Step 7: Add Expense.

Spec: .claude/specs/07-add-expense.md
Agreed additions:
  * a description longer than 200 characters is rejected by the server
  * future dates are allowed

Fixtures (`app`, `client`, `auth_client`, `demo_user_id`, `empty_user_id`)
come from tests/conftest.py, which gives each test a fresh, seeded temp DB.
"""
import sqlite3
from datetime import date

import pytest

import database.db as db
from database.queries import insert_expense

ADD_URL = "/expenses/add"
PROFILE_URL = "/profile"
LOGIN_URL = "/login"

CATEGORIES = [
    "Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other",
]

VALID_FORM = {
    "amount": "50.0",
    "category": "Food",
    "date": "2026-03-20",
    "description": "Lunch",
}


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def _form(**overrides):
    """Return a copy of VALID_FORM with the given fields overridden.

    Passing a value of None removes that field from the form entirely.
    """
    data = dict(VALID_FORM)
    for key, value in overrides.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return data


def _count_expenses(user_id=None):
    conn = db.get_db()
    try:
        if user_id is None:
            return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        return conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def _latest_expense(user_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()


def _redirect_path(response):
    location = response.headers.get("Location", "")
    # Werkzeug may return either a relative or an absolute Location.
    if "://" in location:
        location = "/" + location.split("://", 1)[1].split("/", 1)[1]
    return location.split("?", 1)[0]


def _assert_error_shown(response):
    body = response.get_data(as_text=True)
    assert 'role="alert"' in body or "error" in body.lower(), (
        "Expected the re-rendered form to show a validation error message"
    )


def _assert_form_rerendered(response):
    assert response.status_code == 200, (
        f"Expected 200 re-render on validation error, got {response.status_code}"
    )
    body = response.get_data(as_text=True)
    assert "<form" in body, "Expected the add-expense form to be re-rendered"
    _assert_error_shown(response)


# ------------------------------------------------------------------ #
# Unit tests: insert_expense                                          #
# ------------------------------------------------------------------ #

class TestInsertExpenseHelper:
    def test_insert_expense_valid_data_creates_row(self, app, demo_user_id):
        before = _count_expenses(demo_user_id)

        insert_expense(demo_user_id, 50.0, "Food", "2026-03-20", "Lunch")

        assert _count_expenses(demo_user_id) == before + 1, "Expected one new row"
        row = _latest_expense(demo_user_id)
        assert row["user_id"] == demo_user_id
        assert row["amount"] == pytest.approx(50.0)
        assert row["category"] == "Food"
        assert row["date"] == "2026-03-20"
        assert row["description"] == "Lunch"

    def test_insert_expense_none_description_stored_as_null(self, app, demo_user_id):
        insert_expense(demo_user_id, 12.5, "Transport", "2026-03-21", None)

        row = _latest_expense(demo_user_id)
        assert row["category"] == "Transport"
        assert row["description"] is None, "Expected description stored as NULL"

    def test_insert_expense_sets_created_at(self, app, demo_user_id):
        insert_expense(demo_user_id, 10.0, "Other", "2026-03-22", "Misc")

        row = _latest_expense(demo_user_id)
        assert row["created_at"], "Expected created_at to be populated by default"

    def test_insert_expense_unknown_user_violates_foreign_key(self, app):
        with pytest.raises(sqlite3.IntegrityError):
            insert_expense(999999, 10.0, "Food", "2026-03-20", "Ghost")

    def test_insert_expense_sql_injection_text_stored_literally(self, app, demo_user_id):
        payload = "x'); DROP TABLE expenses; --"

        insert_expense(demo_user_id, 5.0, "Other", "2026-03-20", payload)

        row = _latest_expense(demo_user_id)
        assert row["description"] == payload, "Expected payload stored verbatim"
        assert _count_expenses() > 0, "expenses table must still exist"


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_add_expense_unauthenticated_redirects_to_login(self, client):
        response = client.get(ADD_URL)

        assert response.status_code == 302
        assert _redirect_path(response) == LOGIN_URL

    def test_post_add_expense_unauthenticated_redirects_to_login(self, client):
        response = client.post(ADD_URL, data=VALID_FORM)

        assert response.status_code == 302
        assert _redirect_path(response) == LOGIN_URL

    def test_post_add_expense_unauthenticated_inserts_nothing(self, client):
        before = _count_expenses()

        client.post(ADD_URL, data=VALID_FORM)

        assert _count_expenses() == before, "Unauthenticated POST must not write"


# ------------------------------------------------------------------ #
# GET /expenses/add (authenticated)                                   #
# ------------------------------------------------------------------ #

class TestAddExpenseForm:
    def test_get_add_expense_authenticated_returns_200(self, auth_client):
        response = auth_client.get(ADD_URL)

        assert response.status_code == 200

    def test_get_add_expense_form_posts_to_add_url(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)
        lower = body.lower()

        assert "<form" in lower, "Expected a <form> element"
        assert 'method="post"' in lower, "Expected the form to use method POST"
        assert f'action="{ADD_URL}"' in body, "Expected form action /expenses/add"

    @pytest.mark.parametrize("field", ["amount", "category", "date", "description"])
    def test_get_add_expense_form_has_field(self, auth_client, field):
        body = auth_client.get(ADD_URL).get_data(as_text=True)

        assert f'name="{field}"' in body, f"Expected a form field named {field!r}"

    def test_get_add_expense_category_select_has_all_seven_options(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)

        assert "<select" in body, "Expected a <select> for category"
        for category in CATEGORIES:
            assert f">{category}<" in body or f'value="{category}"' in body, (
                f"Expected category option {category!r}"
            )

    def test_get_add_expense_category_select_has_exactly_seven_options(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)
        start = body.index("<select")
        end = body.index("</select>", start)
        select_html = body[start:end]
        # A placeholder option with an empty value is tolerated.
        real_options = select_html.count("<option") - select_html.count('value=""')

        assert real_options == len(CATEGORIES), (
            f"Expected exactly {len(CATEGORIES)} category options, got {real_options}"
        )

    def test_get_add_expense_amount_input_constraints(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)

        assert 'type="number"' in body, "Expected a number input for amount"
        assert 'step="0.01"' in body
        assert 'min="0.01"' in body

    def test_get_add_expense_date_input_defaults_to_today(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)

        assert 'type="date"' in body, "Expected a date input"
        assert date.today().isoformat() in body, "Expected date to default to today"

    def test_get_add_expense_has_save_button_and_cancel_link(self, auth_client):
        body = auth_client.get(ADD_URL).get_data(as_text=True)

        assert "Save Expense" in body, "Expected a 'Save Expense' submit button"
        assert f'href="{PROFILE_URL}"' in body, "Expected a cancel link to /profile"


# ------------------------------------------------------------------ #
# POST /expenses/add: happy paths                                     #
# ------------------------------------------------------------------ #

class TestAddExpenseSuccess:
    def test_post_valid_expense_redirects_to_profile(self, auth_client):
        response = auth_client.post(ADD_URL, data=VALID_FORM)

        assert response.status_code == 302
        assert _redirect_path(response) == PROFILE_URL

    def test_post_valid_expense_inserts_row_for_logged_in_user(
        self, auth_client, demo_user_id
    ):
        before = _count_expenses(demo_user_id)

        auth_client.post(ADD_URL, data=VALID_FORM)

        assert _count_expenses(demo_user_id) == before + 1, "Expected one new row"
        row = _latest_expense(demo_user_id)
        assert row["amount"] == pytest.approx(50.0)
        assert row["category"] == "Food"
        assert row["date"] == "2026-03-20"
        assert row["description"] == "Lunch"

    def test_post_valid_expense_belongs_to_session_user_only(
        self, client, demo_user_id, empty_user_id
    ):
        client.post(LOGIN_URL, data={"email": "empty@example.com", "password": "password123"})
        demo_before = _count_expenses(demo_user_id)

        response = client.post(ADD_URL, data=VALID_FORM)

        assert response.status_code == 302
        assert _count_expenses(empty_user_id) == 1, "Expense must belong to session user"
        assert _count_expenses(demo_user_id) == demo_before, "Other users unaffected"

    def test_post_valid_expense_appears_on_profile(self, auth_client):
        marker = "Spendly step7 marker expense"
        response = auth_client.post(
            ADD_URL,
            data=_form(description=marker, date="2099-12-31"),
            follow_redirects=True,
        )

        assert response.status_code == 200
        assert marker in response.get_data(as_text=True), (
            "Expected the new expense to appear in the profile transaction list"
        )

    @pytest.mark.parametrize("category", CATEGORIES)
    def test_post_each_valid_category_is_accepted(self, auth_client, demo_user_id, category):
        response = auth_client.post(ADD_URL, data=_form(category=category))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["category"] == category

    def test_post_decimal_amount_is_stored(self, auth_client, demo_user_id):
        auth_client.post(ADD_URL, data=_form(amount="12.75"))

        assert _latest_expense(demo_user_id)["amount"] == pytest.approx(12.75)

    def test_post_smallest_amount_is_accepted(self, auth_client, demo_user_id):
        response = auth_client.post(ADD_URL, data=_form(amount="0.01"))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["amount"] == pytest.approx(0.01)

    def test_post_future_date_is_allowed(self, auth_client, demo_user_id):
        response = auth_client.post(ADD_URL, data=_form(date="2099-01-15"))

        assert response.status_code == 302, "Future dates must be accepted"
        assert _latest_expense(demo_user_id)["date"] == "2099-01-15"


# ------------------------------------------------------------------ #
# POST /expenses/add: description handling                            #
# ------------------------------------------------------------------ #

class TestAddExpenseDescription:
    def test_post_empty_description_stores_null(self, auth_client, demo_user_id):
        before = _count_expenses(demo_user_id)

        response = auth_client.post(ADD_URL, data=_form(description=""))

        assert response.status_code == 302
        assert _redirect_path(response) == PROFILE_URL
        assert _count_expenses(demo_user_id) == before + 1
        assert _latest_expense(demo_user_id)["description"] is None

    def test_post_missing_description_field_stores_null(self, auth_client, demo_user_id):
        response = auth_client.post(ADD_URL, data=_form(description=None))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["description"] is None

    def test_post_whitespace_only_description_stores_null(self, auth_client, demo_user_id):
        response = auth_client.post(ADD_URL, data=_form(description="    "))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["description"] is None

    def test_post_description_is_stripped(self, auth_client, demo_user_id):
        auth_client.post(ADD_URL, data=_form(description="   Dinner out  "))

        assert _latest_expense(demo_user_id)["description"] == "Dinner out"

    def test_post_description_of_200_chars_is_accepted(self, auth_client, demo_user_id):
        text = "a" * 200

        response = auth_client.post(ADD_URL, data=_form(description=text))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["description"] == text

    def test_post_description_over_200_chars_is_rejected(self, auth_client, demo_user_id):
        before = _count_expenses(demo_user_id)

        response = auth_client.post(ADD_URL, data=_form(description="a" * 201))

        _assert_form_rerendered(response)
        assert _count_expenses(demo_user_id) == before, "Over-long description must not be saved"

    def test_post_sql_injection_description_stored_literally(self, auth_client, demo_user_id):
        payload = "Robert'); DROP TABLE expenses; --"

        response = auth_client.post(ADD_URL, data=_form(description=payload))

        assert response.status_code == 302
        assert _latest_expense(demo_user_id)["description"] == payload
        assert _count_expenses() > 0, "expenses table must still exist"


# ------------------------------------------------------------------ #
# POST /expenses/add: validation errors                               #
# ------------------------------------------------------------------ #

class TestAddExpenseValidation:
    @pytest.mark.parametrize(
        "amount",
        [None, "", "0", "0.00", "-5", "-0.01", "abc", "12abc", "nan"],
        ids=["missing", "empty", "zero", "zero-decimal", "negative",
             "small-negative", "non-numeric", "trailing-text", "nan"],
    )
    def test_post_invalid_amount_rerenders_with_error(
        self, auth_client, demo_user_id, amount
    ):
        before = _count_expenses(demo_user_id)

        response = auth_client.post(ADD_URL, data=_form(amount=amount))

        _assert_form_rerendered(response)
        assert _count_expenses(demo_user_id) == before, "Invalid amount must not be saved"

    @pytest.mark.parametrize(
        "category",
        [None, "", "Groceries", "food", "FOOD", "Food; DROP TABLE expenses"],
        ids=["missing", "empty", "unknown", "lowercase", "uppercase", "injection"],
    )
    def test_post_invalid_category_rerenders_with_error(
        self, auth_client, demo_user_id, category
    ):
        before = _count_expenses(demo_user_id)

        response = auth_client.post(ADD_URL, data=_form(category=category))

        _assert_form_rerendered(response)
        assert _count_expenses(demo_user_id) == before, "Invalid category must not be saved"

    @pytest.mark.parametrize(
        "date_value",
        [None, "", "not-a-date", "2026-13-01", "2026-02-30", "20/03/2026", "2026/03/20"],
        ids=["missing", "empty", "garbage", "bad-month", "bad-day",
             "dd-mm-yyyy", "slashes"],
    )
    def test_post_invalid_date_rerenders_with_error(
        self, auth_client, demo_user_id, date_value
    ):
        before = _count_expenses(demo_user_id)

        response = auth_client.post(ADD_URL, data=_form(date=date_value))

        _assert_form_rerendered(response)
        assert _count_expenses(demo_user_id) == before, "Invalid date must not be saved"

    def test_post_validation_error_does_not_redirect(self, auth_client):
        response = auth_client.post(ADD_URL, data=_form(amount="0"))

        assert response.status_code != 302, "Must re-render, not redirect, on error"

    def test_post_validation_error_repopulates_previous_values(self, auth_client):
        response = auth_client.post(
            ADD_URL,
            data={
                "amount": "0",
                "category": "Transport",
                "date": "2026-04-11",
                "description": "Airport taxi",
            },
        )

        _assert_form_rerendered(response)
        body = response.get_data(as_text=True)
        assert "Airport taxi" in body, "Expected description to be re-populated"
        assert "2026-04-11" in body, "Expected date to be re-populated"
        assert "selected" in body, "Expected the chosen category to stay selected"

    def test_post_invalid_category_repopulates_amount(self, auth_client):
        response = auth_client.post(
            ADD_URL, data=_form(amount="321.50", category="Groceries")
        )

        _assert_form_rerendered(response)
        assert "321.5" in response.get_data(as_text=True), (
            "Expected the previously entered amount to be re-populated"
        )


# ------------------------------------------------------------------ #
# Navigation: profile button and navbar link                          #
# ------------------------------------------------------------------ #

class TestAddExpenseNavigation:
    def test_profile_page_has_add_expense_link(self, auth_client):
        body = auth_client.get(PROFILE_URL).get_data(as_text=True)

        assert "Add Expense" in body, "Expected an 'Add Expense' button on profile"
        assert f'href="{ADD_URL}"' in body, "Expected a link to /expenses/add"

    def test_navbar_shows_add_expense_link_when_logged_in(self, auth_client):
        body = auth_client.get("/").get_data(as_text=True)

        assert f'href="{ADD_URL}"' in body, "Expected navbar link to /expenses/add"
        assert "Add Expense" in body

    def test_navbar_hides_add_expense_link_when_logged_out(self, client):
        body = client.get("/").get_data(as_text=True)

        assert f'href="{ADD_URL}"' not in body, (
            "Add Expense link must only be visible when logged in"
        )
