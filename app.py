import calendar
import math
import os
import sqlite3
from datetime import date, datetime

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, get_user_by_email, init_db, seed_db
from database.queries import (
    delete_expense as db_delete_expense,
    get_category_breakdown,
    get_expense,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
    insert_expense,
    update_expense,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

with app.app_context():
    init_db()
    seed_db()

EXPENSE_CATEGORIES = [
    "Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other",
]
DESCRIPTION_MAX_LENGTH = 200


# ------------------------------------------------------------------ #
# Date filter helpers                                                 #
# ------------------------------------------------------------------ #

def _parse_iso_date(value):
    """Return a date for a YYYY-MM-DD string, or None if empty or malformed."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _months_ago(d, n):
    """Return the date n calendar months before d, clamping the day to the month's length."""
    month_index = d.year * 12 + (d.month - 1) - n
    year, month = divmod(month_index, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _date_presets(today):
    """Return the quick-select presets as a list of dicts with ISO date strings."""
    month_start = today.replace(day=1)
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    return [
        {"key": "this_month", "label": "This Month",
         "date_from": month_start.isoformat(), "date_to": month_end.isoformat()},
        {"key": "last_3", "label": "Last 3 Months",
         "date_from": _months_ago(today, 3).isoformat(), "date_to": today.isoformat()},
        {"key": "last_6", "label": "Last 6 Months",
         "date_from": _months_ago(today, 6).isoformat(), "date_to": today.isoformat()},
        {"key": "all", "label": "All Time", "date_from": None, "date_to": None},
    ]


# ------------------------------------------------------------------ #
# Expense form helpers                                                #
# ------------------------------------------------------------------ #

def _validate_expense_form(form):
    """Validate add/edit expense form data. Return (amount, error_message)."""
    category = form.get("category", "")
    description = form.get("description", "").strip()

    try:
        amount = float(form.get("amount", ""))
    except ValueError:
        amount = None
    if amount is not None and not math.isfinite(amount):
        amount = None  # reject "nan" / "inf", which float() accepts

    error = None
    if amount is None:
        error = "Please enter a valid amount."
    elif amount <= 0:
        error = "Amount must be greater than 0."
    elif category not in EXPENSE_CATEGORIES:
        error = "Please choose a valid category."
    elif _parse_iso_date(form.get("date")) is None:
        error = "Please enter a valid date."
    elif len(description) > DESCRIPTION_MAX_LENGTH:
        error = f"Description must be {DESCRIPTION_MAX_LENGTH} characters or fewer."
    return amount, error


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    duplicate_error = "An account with this email already exists."
    error = None
    if not name:
        error = "Please enter your name."
    elif not ("@" in email and "." in email.split("@", 1)[1]):
        error = "Please enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif get_user_by_email(email):
        error = duplicate_error

    if error is None:
        try:
            create_user(name, email, password)
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            error = duplicate_error

    return render_template("register.html", error=error, name=name, email=email)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("profile"))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    error = "Invalid email or password."

    if not email or not password:
        return render_template("login.html", error=error, email=email)

    user = get_user_by_email(email)
    if user and check_password_hash(user["password_hash"], password):
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        return redirect(url_for("profile"))

    return render_template("login.html", error=error, email=email)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user = get_user_by_id(session["user_id"])
    if user is None:
        # Stale session: the user row no longer exists (e.g. DB was reset).
        session.clear()
        return redirect(url_for("login"))

    # ---- Date filter ----
    start = _parse_iso_date(request.args.get("date_from"))
    end = _parse_iso_date(request.args.get("date_to"))
    date_from = date_to = None
    if start and end:
        if start > end:
            flash("Start date must be before end date.")
        else:
            date_from, date_to = start.isoformat(), end.isoformat()

    presets = _date_presets(date.today())
    active_preset = "custom"
    for p in presets:
        if p["date_from"] == date_from and p["date_to"] == date_to:
            active_preset = p["key"]
            break

    # ---- [SUBAGENT 1: transactions] BEGIN ----
    transactions = get_recent_transactions(
        user["id"], date_from=date_from, date_to=date_to
    )
    # ---- [SUBAGENT 1: transactions] END ----

    # ---- [SUBAGENT 2: summary] BEGIN ----
    s = get_summary_stats(user["id"], date_from=date_from, date_to=date_to)
    stats = {
        "total_spent": s["total_spent"],
        "transactions": s["transaction_count"],
        "top_category": s["top_category"],
    }
    # ---- [SUBAGENT 2: summary] END ----

    # ---- [SUBAGENT 3: categories] BEGIN ----
    categories = get_category_breakdown(
        user["id"], date_from=date_from, date_to=date_to
    )
    # ---- [SUBAGENT 3: categories] END ----

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
        presets=presets,
        active_preset=active_preset,
        date_from=date_from,
        date_to=date_to,
    )


@app.route("/analytics")
def analytics():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("analytics.html")


@app.template_filter("inr")
def format_inr(amount):
    """Format a number as rupees with Indian digit grouping, e.g. ₹1,23,456.00."""
    whole, frac = f"{amount:.2f}".split(".")
    sign = "-" if whole.startswith("-") else ""
    whole = whole.lstrip("-")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{sign}₹{whole}.{frac}"


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    if request.method == "GET":
        return render_template(
            "add_expense.html",
            categories=EXPENSE_CATEGORIES,
            form={"date": date.today().isoformat()},
        )

    form = request.form
    category = form.get("category", "")
    description = form.get("description", "").strip()
    amount, error = _validate_expense_form(form)

    if error:
        return render_template(
            "add_expense.html",
            categories=EXPENSE_CATEGORIES,
            form=form,
            error=error,
        )

    insert_expense(
        session["user_id"],
        amount,
        category,
        form["date"],
        description or None,
    )
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    expense = get_expense(id, user_id)
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            categories=EXPENSE_CATEGORIES,
            form=expense,
            expense_id=id,
        )

    form = request.form
    amount, error = _validate_expense_form(form)
    if error:
        return render_template(
            "edit_expense.html",
            categories=EXPENSE_CATEGORIES,
            form=form,
            expense_id=id,
            error=error,
        )

    description = form.get("description", "").strip()
    updated = update_expense(
        id, user_id, amount, form["category"], form["date"], description or None
    )
    if not updated:
        abort(404)
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
def delete_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    if get_expense(id, user_id) is None:
        abort(404)

    db_delete_expense(id, user_id)
    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
