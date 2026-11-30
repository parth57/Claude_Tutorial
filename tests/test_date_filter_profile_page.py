"""Step 6: Date filter for the profile page.

Tests are written against the Step 6 spec
(.claude/specs/06-date-filter-profile-page.md). They use a dedicated test user
with explicitly dated expenses so results do not depend on the seed data,
which is relative to today.
"""
import html as html_lib
import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

import database.db as db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

FILTER_EMAIL = "filter@example.com"
FILTER_PASSWORD = "password123"
FLASH_MSG = "Start date must be before end date."

# Fixed, deterministic dataset (total 1500.00, 5 transactions).
FIXED_EXPENSES = [
    (100.0, "Food", "2024-01-15", "Jan lunch"),
    (200.0, "Transport", "2024-02-01", "Feb cab"),       # lower boundary of Feb
    (300.0, "Bills", "2024-02-15", "Feb bill"),
    (400.0, "Shopping", "2024-02-29", "Feb shoes"),      # upper boundary (leap day)
    (500.0, "Food", "2024-03-10", "Mar dinner"),
]
FEB_DESCRIPTIONS = {"Feb cab", "Feb bill", "Feb shoes"}
OUTSIDE_FEB = {"Jan lunch", "Mar dinner"}


# ------------------------------------------------------------------ #
# Helpers / fixtures                                                  #
# ------------------------------------------------------------------ #

def _insert_expenses(user_id, rows):
    conn = db.get_db()
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, amt, cat, d, desc) for amt, cat, d, desc in rows],
        )
        conn.commit()
    finally:
        conn.close()


def _expense_count(user_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


@pytest.fixture
def filter_user_id(app):
    """A user owning only the FIXED_EXPENSES rows."""
    uid = db.create_user("Filter User", FILTER_EMAIL, FILTER_PASSWORD)
    _insert_expenses(uid, FIXED_EXPENSES)
    return uid


@pytest.fixture
def filter_client(client, filter_user_id):
    """Test client logged in as the filter user."""
    client.post("/login", data={"email": FILTER_EMAIL, "password": FILTER_PASSWORD})
    return client


def _months_back(d, n):
    """Date n calendar months before d (day clamped). Used only for sanity bounds."""
    idx = d.year * 12 + (d.month - 1) - n
    y, m = divmod(idx, 12)
    m += 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue


def _last_day_of_month(d):
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def _anchor_for(html, label):
    """Return (full_tag_text, href) for the <a> whose text is `label`."""
    m = re.search(
        r"(<a\b[^>]*>)\s*" + re.escape(label) + r"\s*</a>", html, re.S
    )
    assert m, f"Expected a preset link labelled {label!r} in the page"
    tag = m.group(1)
    href_m = re.search(r'href="([^"]*)"', tag)
    assert href_m, f"Preset link {label!r} has no href"
    return tag, html_lib.unescape(href_m.group(1))


def _is_active(tag):
    return "active" in tag or "aria-current" in tag


def _get(client, **params):
    resp = client.get("/profile", query_string=params)
    assert resp.status_code == 200, f"Expected 200 for /profile {params}"
    return resp.get_data(as_text=True)


def _transaction_count_shown(html):
    m = re.search(r"Transactions\s*</span>\s*<span[^>]*>\s*(\d+)\s*<", html)
    assert m, "Expected a Transactions stat in the summary row"
    return int(m.group(1))


def _assert_unfiltered(html):
    assert "₹1,500.00" in html, "Expected unfiltered total ₹1,500.00"
    assert _transaction_count_shown(html) == 5
    for desc in FEB_DESCRIPTIONS | OUTSIDE_FEB:
        assert desc in html, f"Expected {desc!r} in unfiltered view"


# ------------------------------------------------------------------ #
# Query helpers: get_summary_stats                                    #
# ------------------------------------------------------------------ #

class TestSummaryStatsFilter:
    def test_summary_stats_no_dates_returns_all(self, filter_user_id):
        stats = get_summary_stats(filter_user_id)
        assert stats["total_spent"] == 1500.0
        assert stats["transaction_count"] == 5
        assert stats["top_category"] == "Food"

    def test_summary_stats_explicit_none_matches_unfiltered(self, filter_user_id):
        assert get_summary_stats(filter_user_id, date_from=None, date_to=None) == \
            get_summary_stats(filter_user_id)

    def test_summary_stats_range_filters_inclusive(self, filter_user_id):
        stats = get_summary_stats(filter_user_id, date_from="2024-02-01", date_to="2024-02-29")
        assert stats["total_spent"] == 900.0, "Both Feb boundaries must be included"
        assert stats["transaction_count"] == 3
        assert stats["top_category"] == "Shopping"

    def test_summary_stats_single_day_range(self, filter_user_id):
        stats = get_summary_stats(filter_user_id, date_from="2024-02-15", date_to="2024-02-15")
        assert stats["total_spent"] == 300.0
        assert stats["transaction_count"] == 1
        assert stats["top_category"] == "Bills"

    def test_summary_stats_empty_range_zeroes(self, filter_user_id):
        stats = get_summary_stats(filter_user_id, date_from="2030-01-01", date_to="2030-12-31")
        assert stats["total_spent"] == 0
        assert stats["transaction_count"] == 0

    def test_summary_stats_range_excludes_other_users(self, filter_user_id, demo_user_id):
        stats = get_summary_stats(filter_user_id, date_from="2000-01-01", date_to="2099-12-31")
        assert stats["total_spent"] == 1500.0
        assert stats["transaction_count"] == 5


# ------------------------------------------------------------------ #
# Query helpers: get_recent_transactions                              #
# ------------------------------------------------------------------ #

class TestRecentTransactionsFilter:
    def test_transactions_no_dates_returns_all(self, filter_user_id):
        txns = get_recent_transactions(filter_user_id)
        assert {t["description"] for t in txns} == FEB_DESCRIPTIONS | OUTSIDE_FEB

    def test_transactions_explicit_none_matches_unfiltered(self, filter_user_id):
        assert get_recent_transactions(filter_user_id, date_from=None, date_to=None) == \
            get_recent_transactions(filter_user_id)

    def test_transactions_range_filters_inclusive(self, filter_user_id):
        txns = get_recent_transactions(filter_user_id, date_from="2024-02-01", date_to="2024-02-29")
        assert {t["description"] for t in txns} == FEB_DESCRIPTIONS

    def test_transactions_range_keeps_newest_first_order(self, filter_user_id):
        txns = get_recent_transactions(filter_user_id, date_from="2024-02-01", date_to="2024-02-29")
        assert [t["description"] for t in txns] == ["Feb shoes", "Feb bill", "Feb cab"]

    def test_transactions_range_respects_limit(self, filter_user_id):
        txns = get_recent_transactions(
            filter_user_id, limit=2, date_from="2024-02-01", date_to="2024-02-29"
        )
        assert [t["description"] for t in txns] == ["Feb shoes", "Feb bill"]

    def test_transactions_empty_range_returns_empty_list(self, filter_user_id):
        assert get_recent_transactions(
            filter_user_id, date_from="2030-01-01", date_to="2030-12-31"
        ) == []


# ------------------------------------------------------------------ #
# Query helpers: get_category_breakdown                               #
# ------------------------------------------------------------------ #

class TestCategoryBreakdownFilter:
    def test_categories_no_dates_returns_all(self, filter_user_id):
        cats = get_category_breakdown(filter_user_id)
        assert {c["name"] for c in cats} == {"Food", "Transport", "Bills", "Shopping"}
        food = next(c for c in cats if c["name"] == "Food")
        assert food["amount"] == 600.0

    def test_categories_explicit_none_matches_unfiltered(self, filter_user_id):
        assert get_category_breakdown(filter_user_id, date_from=None, date_to=None) == \
            get_category_breakdown(filter_user_id)

    def test_categories_range_filters_and_orders(self, filter_user_id):
        cats = get_category_breakdown(filter_user_id, date_from="2024-02-01", date_to="2024-02-29")
        assert [(c["name"], c["amount"]) for c in cats] == [
            ("Shopping", 400.0), ("Bills", 300.0), ("Transport", 200.0)
        ]
        assert "Food" not in {c["name"] for c in cats}, "Food is outside February"

    def test_categories_range_pct_sums_to_100(self, filter_user_id):
        # 400/300/200 of 900 -> 44.4/33.3/22.2: plain rounding gives 99.
        cats = get_category_breakdown(filter_user_id, date_from="2024-02-01", date_to="2024-02-29")
        assert all(isinstance(c["pct"], int) for c in cats)
        assert sum(c["pct"] for c in cats) == 100

    def test_categories_empty_range_returns_empty_list(self, filter_user_id):
        assert get_category_breakdown(
            filter_user_id, date_from="2030-01-01", date_to="2030-12-31"
        ) == []


# ------------------------------------------------------------------ #
# Route: auth guard                                                   #
# ------------------------------------------------------------------ #

def test_profile_filter_requires_login(client):
    resp = client.get("/profile", query_string={"date_from": "2024-02-01", "date_to": "2024-02-29"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login"), "Unauthenticated users go to /login"


# ------------------------------------------------------------------ #
# Route: unfiltered and valid custom ranges                           #
# ------------------------------------------------------------------ #

class TestProfileRouteFilter:
    def test_profile_no_params_shows_all_expenses(self, filter_client):
        html = _get(filter_client)
        _assert_unfiltered(html)
        assert FLASH_MSG not in html

    def test_profile_custom_range_filters_summary(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        assert "₹900.00" in html, "Filtered total should be ₹900.00"
        assert "₹1,500.00" not in html, "Unfiltered total must not appear"
        assert _transaction_count_shown(html) == 3

    def test_profile_custom_range_filters_transactions(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        for desc in FEB_DESCRIPTIONS:
            assert desc in html, f"{desc!r} is inside the range"
        for desc in OUTSIDE_FEB:
            assert desc not in html, f"{desc!r} is outside the range"

    def test_profile_custom_range_filters_categories(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        assert html.count('class="pf-cat-name"') == 3
        assert "Food" not in html, "Food only has expenses outside February"
        cats = re.findall(r'class="pf-cat-name">([^<]+)<', html)
        assert cats == ["Shopping", "Bills", "Transport"], "Breakdown sorted by amount desc"

    def test_profile_single_day_range(self, filter_client):
        html = _get(filter_client, date_from="2024-02-15", date_to="2024-02-15")
        assert "Feb bill" in html
        assert "Feb cab" not in html and "Feb shoes" not in html
        assert "₹300.00" in html
        assert _transaction_count_shown(html) == 1

    def test_profile_empty_range_shows_zero_state(self, filter_client):
        html = _get(filter_client, date_from="2030-01-01", date_to="2030-12-31")
        assert "₹0.00" in html, "Empty range shows ₹0.00 total"
        assert _transaction_count_shown(html) == 0
        assert html.count('class="pf-cat-name"') == 0, "Empty category breakdown"
        for desc in FEB_DESCRIPTIONS | OUTSIDE_FEB:
            assert desc not in html
        assert FLASH_MSG not in html

    def test_profile_valid_range_has_no_flash(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        assert FLASH_MSG not in html

    def test_profile_filtered_amounts_show_rupee(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        for amt in ("₹900.00", "₹400.00", "₹300.00", "₹200.00"):
            assert amt in html, f"Expected {amt} in filtered view"

    def test_profile_filter_does_not_modify_db(self, filter_client, filter_user_id):
        before = _expense_count(filter_user_id)
        _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        _get(filter_client, date_from="2024-03-01", date_to="2024-02-01")
        assert _expense_count(filter_user_id) == before, "Filtering is read-only"

    def test_profile_filter_only_shows_own_expenses(self, filter_client, demo_user_id):
        html = _get(filter_client, date_from="2000-01-01", date_to="2099-12-31")
        assert "Electricity bill" not in html, "Demo user's expenses must not leak"
        assert "₹1,500.00" in html

    def test_profile_custom_range_reflected_in_form_inputs(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        assert re.search(r'<input[^>]*type="date"[^>]*>', html), "Expected date inputs"
        assert 'value="2024-02-01"' in html
        assert 'value="2024-02-29"' in html


# ------------------------------------------------------------------ #
# Route: invalid input falls back to unfiltered                      #
# ------------------------------------------------------------------ #

class TestProfileRouteInvalidInput:
    @pytest.mark.parametrize("bad", [
        "not-a-date",
        "2024-13-01",
        "2023-02-29",          # not a leap year
        "2024-02-30",
        "01-02-2024",
        "2024/02/01",
        "",
        "2024-01-01' OR '1'='1",
        "2024-01-01" * 500,
    ])
    def test_profile_malformed_date_from_falls_back(self, filter_client, bad):
        html = _get(filter_client, date_from=bad, date_to="2024-02-29")
        _assert_unfiltered(html)
        assert FLASH_MSG not in html, "Malformed dates fail silently"

    @pytest.mark.parametrize("bad", ["not-a-date", "2024-02-30", "'; DROP TABLE expenses; --"])
    def test_profile_malformed_date_to_falls_back(self, filter_client, filter_user_id, bad):
        html = _get(filter_client, date_from="2024-02-01", date_to=bad)
        _assert_unfiltered(html)
        assert FLASH_MSG not in html
        assert _expense_count(filter_user_id) == 5, "Injection attempt must not alter data"

    @pytest.mark.parametrize("params", [
        {"date_from": "2024-02-01"},
        {"date_to": "2024-02-29"},
    ])
    def test_profile_single_bound_falls_back(self, filter_client, params):
        html = _get(filter_client, **params)
        _assert_unfiltered(html)
        assert FLASH_MSG not in html

    def test_profile_reversed_range_flashes_and_falls_back(self, filter_client):
        html = _get(filter_client, date_from="2024-02-29", date_to="2024-02-01")
        assert FLASH_MSG in html, "Reversed range must flash an error"
        _assert_unfiltered(html)

    def test_profile_reversed_range_flash_shown_once(self, filter_client):
        _get(filter_client, date_from="2024-02-29", date_to="2024-02-01")
        html = _get(filter_client)
        assert FLASH_MSG not in html, "Flash must not persist to the next request"


# ------------------------------------------------------------------ #
# Presets                                                             #
# ------------------------------------------------------------------ #

PRESET_LABELS = ["This Month", "Last 3 Months", "Last 6 Months", "All Time"]


class TestPresets:
    def test_profile_renders_all_preset_links(self, filter_client):
        html = _get(filter_client)
        for label in PRESET_LABELS:
            tag, href = _anchor_for(html, label)
            assert urlparse(href).path == "/profile", f"{label} must link to /profile"

    def test_preset_all_time_has_no_query_params(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        _, href = _anchor_for(html, "All Time")
        parsed = urlparse(href)
        assert parsed.path == "/profile"
        assert parsed.query == "", "All Time must be a clean /profile URL"

    def test_preset_this_month_range(self, filter_client):
        today = date.today()
        html = _get(filter_client)
        _, href = _anchor_for(html, "This Month")
        q = parse_qs(urlparse(href).query)
        assert q["date_from"] == [today.replace(day=1).isoformat()]
        assert q["date_to"] == [_last_day_of_month(today).isoformat()]

    @pytest.mark.parametrize("label,months", [("Last 3 Months", 3), ("Last 6 Months", 6)])
    def test_preset_last_n_months_range(self, filter_client, label, months):
        today = date.today()
        html = _get(filter_client)
        _, href = _anchor_for(html, label)
        q = parse_qs(urlparse(href).query)
        assert q["date_to"] == [today.isoformat()], f"{label} window ends today"
        start = date.fromisoformat(q["date_from"][0])
        expected = _months_back(today, months)
        assert abs((start - expected).days) <= 3, (
            f"{label} should start about {months} months before today, got {start}"
        )

    def test_preset_this_month_filters_data(self, client, app):
        today = date.today()
        first = today.replace(day=1)
        last = _last_day_of_month(today)
        uid = db.create_user("Preset User", "preset@example.com", FILTER_PASSWORD)
        _insert_expenses(uid, [
            (111.0, "Food", first.isoformat(), "Month first day"),
            (222.0, "Bills", last.isoformat(), "Month last day"),
            (333.0, "Travel", (first - timedelta(days=1)).isoformat(), "Prev month last day"),
        ])
        client.post("/login", data={"email": "preset@example.com", "password": FILTER_PASSWORD})
        _, href = _anchor_for(_get(client), "This Month")
        resp = client.get(href)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "Month first day" in html and "Month last day" in html
        assert "Prev month last day" not in html
        assert "₹333.00" in html, "111 + 222 = ₹333.00 total"
        assert "Travel" not in html

    @pytest.mark.parametrize("label,inside_days,outside_days", [
        ("Last 3 Months", 60, 100),
        ("Last 6 Months", 150, 200),
    ])
    def test_preset_last_n_months_filters_data(self, client, app, label, inside_days, outside_days):
        today = date.today()
        uid = db.create_user("Window User", "window@example.com", FILTER_PASSWORD)
        _insert_expenses(uid, [
            (10.0, "Food", today.isoformat(), "Today expense"),
            (20.0, "Bills", (today - timedelta(days=inside_days)).isoformat(), "Inside window"),
            (40.0, "Travel", (today - timedelta(days=outside_days)).isoformat(), "Outside window"),
            (80.0, "Shopping", (today + timedelta(days=1)).isoformat(), "Tomorrow expense"),
        ])
        client.post("/login", data={"email": "window@example.com", "password": FILTER_PASSWORD})
        _, href = _anchor_for(_get(client), label)
        resp = client.get(href)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "Today expense" in html, "Window is inclusive of today"
        assert "Inside window" in html
        assert "Outside window" not in html
        assert "Tomorrow expense" not in html, "Window ends today"
        assert "₹30.00" in html, "10 + 20 = ₹30.00 total"

    def test_preset_all_time_shows_everything(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        _, href = _anchor_for(html, "All Time")
        resp = filter_client.get(href)
        assert resp.status_code == 200
        _assert_unfiltered(resp.get_data(as_text=True))


# ------------------------------------------------------------------ #
# Active state highlighting                                           #
# ------------------------------------------------------------------ #

class TestActiveState:
    def test_all_time_active_when_no_filter(self, filter_client):
        html = _get(filter_client)
        tag, _ = _anchor_for(html, "All Time")
        assert _is_active(tag), "All Time should be highlighted with no filter"
        for label in ("This Month", "Last 3 Months", "Last 6 Months"):
            assert not _is_active(_anchor_for(html, label)[0]), f"{label} should not be active"

    @pytest.mark.parametrize("label", ["This Month", "Last 3 Months", "Last 6 Months"])
    def test_preset_active_when_selected(self, filter_client, label):
        _, href = _anchor_for(_get(filter_client), label)
        resp = filter_client.get(href)
        html = resp.get_data(as_text=True)
        assert _is_active(_anchor_for(html, label)[0]), f"{label} should be highlighted"
        for other in PRESET_LABELS:
            if other != label:
                assert not _is_active(_anchor_for(html, other)[0]), f"{other} should not be active"

    def test_custom_range_no_preset_active(self, filter_client):
        html = _get(filter_client, date_from="2024-02-01", date_to="2024-02-29")
        for label in PRESET_LABELS:
            assert not _is_active(_anchor_for(html, label)[0]), (
                f"{label} must not be active for a custom range"
            )
        form = re.search(r"<form\b[^>]*>", html)
        assert form and "active" in form.group(0), "Custom range form should be highlighted"

    def test_reversed_range_falls_back_to_all_time_active(self, filter_client):
        html = _get(filter_client, date_from="2024-02-29", date_to="2024-02-01")
        assert _is_active(_anchor_for(html, "All Time")[0])
