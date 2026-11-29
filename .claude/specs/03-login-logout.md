# Spec: Login and Logout

## Overview
Let registered users sign in and out. Today `GET /login` renders `templates/login.html`, but the form posts to `/login` and nothing handles it, and `/logout` is a placeholder string. This step adds a `POST /login` handler. It checks the email and password against the `users` table with werkzeug's `check_password_hash`, stores the user's id and name in Flask's signed `session` cookie on success, and redirects to `/profile`. `GET /logout` clears the session and redirects to the landing page. The navbar in `base.html` changes based on whether someone is signed in. Login comes straight after registration because every later step (profile, adding, editing and deleting expenses) needs to know who the current user is.

## Depends on
- Step 1 (Database Setup): the `users` table and `get_db()`.
- Step 2 (Registration): real user accounts with werkzeug password hashes, and the `get_user_by_email()` helper in `database/db.py`.

## Routes
- `GET /login`: renders the sign-in form (already exists). If the user is already signed in, redirect to `/profile`. Access: public.
- `POST /login`: validates the credentials. On success it sets the session and redirects to `/profile`. On failure it re-renders `login.html` with an error. Access: public.
- `GET /logout`: clears the session and redirects to `/` (the landing page). Replaces the Step 3 placeholder. Access: public (it is harmless when nobody is signed in).

Both login methods are handled by the existing `login` view function and logout by the existing `logout` function, so `url_for('login')` and `url_for('logout')` keep working.

`/profile` stays a placeholder (Step 4). After a successful login the user lands on its placeholder string. That is expected for now.

## Database changes
No database changes. The `users` table in `database/db.py` already has everything login needs (`id`, `name`, `email`, `password_hash`), and `get_user_by_email(email)` already exists.

## Templates
- **Create:** none.
- **Modify:**
  - `templates/login.html`
    - Change `action="/login"` to `action="{{ url_for('login') }}"`.
    - Keep the typed email after an error: add `value="{{ email or '' }}"` to the email input. Never refill the password.
  - `templates/base.html`
    - Navbar links depend on `session.user_id`:
      - Signed out: keep "Sign in" and "Get started" as they are.
      - Signed in: show the user's name (from `session.user_name`) and a "Sign out" link to `url_for('logout')`. Reuse the existing `nav-links` / `nav-cta` classes.

## Files to change
- `app.py`:
  - Import `session` from flask and `os` from the standard library.
  - Set `app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")`.
  - Change `login()` to `methods=["GET", "POST"]` and add the POST handling.
  - Replace the `logout()` placeholder with the real implementation.
- `templates/login.html`: the changes listed under Templates.
- `templates/base.html`: the changes listed under Templates.

## Files to create
None.

## New dependencies
No new dependencies. Use Flask's built-in `session` and `werkzeug.security.check_password_hash`, which are already installed. Do not add `flask-login`.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterized queries only. Reuse `get_user_by_email()` rather than writing new SQL.
- Passwords are checked with werkzeug's `check_password_hash`. Never compare plain passwords, and never store or log the password.
- Use CSS variables and never hardcode hex values. The existing `.auth-*`, `.form-*`, `.btn-submit` and `.nav-*` styles should be enough, so no new CSS is expected.
- All templates extend `base.html`.
- Strip whitespace from `email` and lowercase it before looking it up, matching how Step 2 stores emails.
- Use one generic error for both an unknown email and a wrong password: "Invalid email or password." Never reveal which one was wrong.
- An empty email or password shows the same generic error without querying the database.
- On successful login, call `session.clear()` first, then set `session["user_id"]` and `session["user_name"]`.
- Logout calls `session.clear()` and redirects. Do not render a template.
- Read the secret key from the `SECRET_KEY` environment variable, with a dev fallback. Do not commit a real secret.
- Do not add a `login_required` decorator or protect `/profile` yet. That belongs to Step 4.
- Leave every other placeholder route (`/profile`, `/expenses/...`) untouched.

## Definition of done
- [ ] `GET /login` still renders the form with no errors when signed out.
- [ ] Signing in as `demo@spendly.com` / `demo123` redirects to `/profile` and shows its placeholder string.
- [ ] Signing in with the email in different letter case or with surrounding spaces (e.g. ` DEMO@Spendly.com `) also works.
- [ ] A wrong password shows "Invalid email or password." and the email field keeps what was typed while the password field is empty.
- [ ] An unregistered email shows the same "Invalid email or password." message.
- [ ] After signing in, the navbar on every page shows the user's name and "Sign out" instead of "Sign in" / "Get started".
- [ ] Visiting `/login` while signed in redirects to `/profile`.
- [ ] Clicking "Sign out" redirects to the landing page, and the navbar shows "Sign in" / "Get started" again.
- [ ] Visiting `/logout` while signed out redirects to `/` without an error.
- [ ] A user created through `/register` can sign in with the password they chose.
- [ ] Registration, landing, terms and privacy pages still load, and the remaining placeholder routes return their placeholder strings.
- [ ] The app starts with `python app.py` without errors.
