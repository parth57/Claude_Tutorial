# Spec: Registration

## Overview
Make the existing registration page actually create accounts. Today `GET /register` renders `templates/register.html`, but the form posts to `/register` and nothing handles it. This step adds a `POST /register` handler. It validates the name, email and password, rejects duplicate emails, and stores the new user in the `users` table with a werkzeug password hash. On success it redirects to the login page. Registration comes straight after the database setup because every later step (login, profile, expenses) needs real user accounts. Logging the user in automatically is out of scope here: sessions arrive with login and logout in Step 3.

## Depends on
- Step 1 (Database Setup): the `users` table, `get_db()`, and `init_db()` being called at startup in `app.py`.

## Routes
- `GET /register`: renders the registration form (already exists). Access: public.
- `POST /register`: validates input, creates the user, then redirects to `/login`. On a validation error it re-renders `register.html` with an error message. Access: public.

Both methods are handled by the existing `register` view function, so `url_for('register')` keeps working.

## Database changes
No database changes. The `users` table in `database/db.py` already has `id`, `name`, `email` (UNIQUE NOT NULL), `password_hash` and `created_at`.

New helper functions in `database/db.py` (code only, no schema change):
- `get_user_by_email(email)`: returns the matching `users` row, or `None`.
- `create_user(name, email, password)`: hashes the password with `generate_password_hash`, inserts the row with a parameterized query, commits, and returns the new user's id.

## Templates
- **Create:** none.
- **Modify:** `templates/register.html`
  - Keep what the user typed after an error: add `value="{{ name or '' }}"` to the name input and `value="{{ email or '' }}"` to the email input. Never refill the password.
  - Add `minlength="8"` to the password input, to match the "Min. 8 characters" placeholder.
  - Change `action="/register"` to `action="{{ url_for('register') }}"`.

## Files to change
- `app.py`:
  - Import `request`, `redirect` and `url_for` from flask.
  - Import `create_user` and `get_user_by_email` from `database.db`.
  - Change `register()` to `methods=["GET", "POST"]` and add the POST handling.
- `database/db.py`: add `get_user_by_email()` and `create_user()`.
- `templates/register.html`: the changes listed under Templates.

## Files to create
None.

## New dependencies
No new dependencies. Use `werkzeug.security`, which is already installed.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterized queries only. Never use string formatting in SQL.
- Hash passwords with werkzeug's `generate_password_hash`. Never store or log the plain password.
- Use CSS variables and never hardcode hex values. The existing `.auth-*`, `.form-*` and `.btn-submit` styles in `static/css/style.css` should be enough, so no new CSS is expected.
- All templates extend `base.html`.
- Validation runs on the server. Do not rely only on HTML `required` and `minlength`.
  - Strip whitespace from `name` and `email`.
  - Lowercase `email` before checking it and storing it.
  - `name` must not be empty.
  - `email` must contain `@` and a `.` after it.
  - `password` must be at least 8 characters.
- If the email is already taken, show "An account with this email already exists." Also catch `sqlite3.IntegrityError` on insert as a fallback.
- Show one error at a time through the template's existing `{{ error }}` block.
- Leave every other placeholder route (`/logout`, `/profile`, `/expenses/...`) untouched.
- Do not add sessions, `flask-login` or a `secret_key`. Those belong to Step 3.

## Definition of done
- [ ] `GET /register` still renders the form with no errors.
- [ ] Submitting a valid name, email and 8+ character password redirects to `/login`.
- [ ] The new user appears in `users` with a lowercased email and a `password_hash` that starts with `scrypt:` (not the plain password).
- [ ] `check_password_hash(row["password_hash"], <password>)` returns True for the new user.
- [ ] Registering again with the same email, in any letter case (e.g. `DEMO@spendly.com`), shows "An account with this email already exists." and creates no row.
- [ ] An empty name, an invalid email, or a password under 8 characters each re-render the form with a matching error, and no row is created.
- [ ] After an error, the name and email fields keep what was typed, and the password field is empty.
- [ ] The landing, login, terms and privacy pages still load, and the placeholder routes return their placeholder strings.
- [ ] The app starts with `python app.py` without errors.
