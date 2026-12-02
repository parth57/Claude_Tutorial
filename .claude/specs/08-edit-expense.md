# Spec: Edit Expense

## Overview
Step 8 lets a logged-in user correct an existing expense. The route
`/expenses/<int:id>/edit` already exists as a placeholder that returns a string; this step
upgrades it to a GET + POST handler. GET shows the add-expense style form pre-filled with
the saved values, and POST validates the input, updates the row, and redirects to the
profile page. Users may only edit their own expenses. Each row in the profile's
transaction table gets an "Edit" link so the feature is reachable from the UI.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 5 / 6: Profile page with transaction table and date filter
- Step 7: Add Expense (form template, validation rules, `EXPENSE_CATEGORIES`)

## Routes
- `GET /expenses/<int:id>/edit` — render the form pre-filled with the expense — logged-in only (owner only)
- `POST /expenses/<int:id>/edit` — validate and update the expense, redirect to `/profile` — logged-in only (owner only)

Behaviour:
- Not logged in: redirect to `/login`
- Expense does not exist, or belongs to another user: respond 404 (do not reveal that the id exists)

`/expenses/<int:id>/delete` stays a placeholder (Step 9).

## Database changes
No database changes. The existing `expenses` table already has every column needed.
Two query helpers are added (see Files to change).

## Templates
- **Create:** `templates/edit_expense.html`
  - Extends `base.html`
  - Same fields and layout as `add_expense.html`: amount, category (select with the 7 fixed categories), date, description (max 200 chars)
  - Form posts to `url_for('edit_expense', id=expense_id)`
  - Heading "Edit expense", submit button "Update Expense", cancel link to `url_for('profile')`
  - Shows the validation error and re-populates submitted values on failure
  - Reuses `css/add_expense.css` (loaded through the `head` block); no new stylesheet unless needed
- **Modify:** `templates/profile.html`
  - Add an "Actions" column header and an "Edit" link per transaction row pointing to `url_for('edit_expense', id=t.id)`

## Files to change
- `app.py`
  - Replace the `edit_expense` placeholder with a GET+POST handler
  - Import `abort` from flask and `get_expense`, `update_expense` from `database.queries`
  - Extract the validation currently inline in `add_expense` into a shared helper (e.g. `_validate_expense_form(form)` returning `(amount, error)`) so add and edit use identical rules; `add_expense` behaviour must not change
- `database/queries.py`
  - Add `get_expense(expense_id, user_id)` — returns the row as a dict (`id`, `amount`, `category`, `date` in raw `YYYY-MM-DD`, `description`) or `None` when missing or not owned by `user_id`
  - Add `update_expense(expense_id, user_id, amount, category, date, description)` — `UPDATE ... WHERE id = ? AND user_id = ?`, returns True if a row changed
  - Add `"id"` to each dict returned by `get_recent_transactions` (the existing keys and date formatting must stay the same)
- `templates/profile.html` — Edit link and column header

## Files to create
- `templates/edit_expense.html`
- `tests/test_edit_expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL
- Passwords hashed with werkzeug (no password changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles
- Currency always displays as ₹
- Ownership is enforced in SQL (`AND user_id = ?`) on both read and update, not only in the route
- Validation matches Step 7: amount is a finite number greater than 0, category is in `EXPENSE_CATEGORIES`, date is a valid `YYYY-MM-DD`, description is optional, stripped, at most 200 chars, stored as `NULL` when blank
- On validation error re-render the form (HTTP 200) with the submitted values, never the stored ones
- On success redirect to `url_for("profile")`
- Keep the existing `edit_expense` function name so `url_for('edit_expense')` keeps working
- Leave the delete placeholder and any other later-step placeholders untouched

## Definition of done
- [ ] Visiting `/expenses/<id>/edit` while logged out redirects to `/login`
- [ ] Each row in the profile transaction table has an Edit link that opens the edit form for that expense
- [ ] The edit form is pre-filled with the expense's current amount, category, date, and description
- [ ] Changing any field and submitting redirects to `/profile`, and the transaction list shows the updated values
- [ ] Clearing the description and submitting saves the expense with no description, with no error
- [ ] A missing, zero, negative, or non-numeric amount re-renders the form with an error and the typed values retained
- [ ] An invalid category or invalid date re-renders the form with an error
- [ ] A description longer than 200 characters re-renders the form with an error
- [ ] Requesting the edit page for an id that does not exist returns 404
- [ ] Logged in as user A, requesting or POSTing to user B's expense id returns 404 and B's data is unchanged
- [ ] Cancel returns to `/profile` without changing anything
- [ ] The Add Expense page and the profile page filters still work as before
- [ ] `pytest` passes, including the new `tests/test_edit_expense.py`
