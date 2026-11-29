import os
import sqlite3

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, get_user_by_email, init_db, seed_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

with app.app_context():
    init_db()
    seed_db()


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

    # Sample data for the design step; a later step replaces this with real queries.
    user = {
        "name": session.get("user_name", ""),
        "email": "demo@spendly.com",
        "member_since": "November 2026",
    }
    transactions = [
        {"date": "26 Nov 2026", "description": "Gift wrapping", "category": "Other", "amount": 200.0},
        {"date": "22 Nov 2026", "description": "Dinner with friends", "category": "Food", "amount": 280.0},
        {"date": "18 Nov 2026", "description": "New shoes", "category": "Shopping", "amount": 2499.0},
        {"date": "14 Nov 2026", "description": "Movie tickets", "category": "Entertainment", "amount": 350.0},
        {"date": "11 Nov 2026", "description": "Pharmacy", "category": "Health", "amount": 600.0},
        {"date": "08 Nov 2026", "description": "Electricity bill", "category": "Bills", "amount": 1850.0},
        {"date": "05 Nov 2026", "description": "Auto rickshaw to office", "category": "Transport", "amount": 120.0},
        {"date": "02 Nov 2026", "description": "Groceries", "category": "Food", "amount": 450.0},
    ]

    totals = {}
    for t in transactions:
        totals[t["category"]] = totals.get(t["category"], 0) + t["amount"]
    total_spent = sum(totals.values())
    categories = [
        {"name": name, "amount": amount, "percent": round(amount / total_spent * 100, 1)}
        for name, amount in sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    ]
    stats = {
        "total_spent": total_spent,
        "transactions": len(transactions),
        "top_category": categories[0]["name"] if categories else "—",
    }

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
    )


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

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
