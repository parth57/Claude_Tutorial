# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Spendly is a Flask expense-tracker built step by step as a course project. Many parts are deliberately left as stubs for students to build in numbered steps. Placeholder routes in `app.py` return strings like `"Add expense — coming in Step 7"`, and `database/db.py` holds only a comment describing what to write. Keep that step-by-step structure: implement only the step being worked on, and leave the other placeholders alone unless asked.

## Commands

```bash
conda activate Claude_Tutorial   # project uses this conda env, not a venv
pip install -r requirements.txt

python app.py              # dev server with debug on, at http://localhost:5001 (not 5000)

pytest                     # run all tests (pytest + pytest-flask are installed)
pytest tests/test_x.py::test_name   # run a single test
```

No tests or linter config exist yet. pytest-flask expects an `app` fixture in `conftest.py` when tests are added.

## Architecture

- **`app.py`**: the whole app is one module-level `Flask` instance with every route in it (no blueprints, no app factory). Templates call `url_for('<function_name>')`, so renaming a view function breaks links in the templates.
- **`database/db.py`**: planned to expose `get_db()` (SQLite connection with `row_factory` set and foreign keys enabled), `init_db()` (`CREATE TABLE IF NOT EXISTS`), and `seed_db()` (sample data). The SQLite file `expense_tracker.db` is gitignored.
- **Templates**: every page extends `templates/base.html`, which holds the shared navbar, footer, and Google Fonts (DM Serif Display / DM Sans). It provides the blocks `title`, `head` (per-page CSS), `content`, and `scripts`.
- **Static files**: `static/css/style.css` is the global stylesheet. The landing page also loads `static/css/landing.css` through the `head` block, and its classes use the `lp-` prefix. `static/js/main.js` is an empty placeholder.
- The audience is in India, so amounts are in rupees (₹).

## Conventions

Commit messages use a short area prefix, for example `landing: add privacy policy page and route`.
