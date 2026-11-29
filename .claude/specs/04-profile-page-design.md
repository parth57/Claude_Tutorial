# Spec: Profile Page Design

## Overview
Replace the `/profile` placeholder ("Profile page — coming in Step 4") with a real, styled profile page. After Step 3, a successful login lands on that placeholder string, so this is the first page a signed-in user sees. This step is about **design and layout**: the page shows a user info card, a row of summary stats, a recent-transactions table and a spending-by-category breakdown. The user's name comes from the session. The other figures (email, member-since date, totals, transactions, categories) are **hardcoded sample data passed from the view**, so the layout can be built and reviewed before any real queries are written. Wiring the page to live data from the `expenses` table belongs to a later step. This step also protects `/profile`, so signed-out visitors are sent to `/login`.

## Depends on
- Step 1 (Database Setup): the `users` and `expenses` tables exist. They aren't queried yet, but the sample data mirrors their columns.
- Step 2 (Registration): user accounts exist.
- Step 3 (Login and Logout): `session["user_id"]` and `session["user_name"]` are set on login, and the navbar already reacts to the session.

## Routes
- `GET /profile`: renders `templates/profile.html`. If `session.user_id` is missing, redirect to `url_for('login')`. Replaces the Step 4 placeholder. Access: logged-in.

Keep the view function named `profile` so `url_for('profile')` (used by `login()`) keeps working.

No other new routes.

## Database changes
No database changes. `database/db.py` already defines `users` (`id`, `name`, `email`, `password_hash`, `created_at`) and `expenses` (`id`, `user_id`, `amount`, `category`, `date`, `description`, `created_at`). This step doesn't add any query helpers.

## Templates
- **Create:** `templates/profile.html`, which extends `base.html` and fills the `title`, `head` and `content` blocks. Sections, top to bottom:
  1. **User info card:** an avatar circle with the user's initials (computed from the name), the name, the email, and "Member since <Month YYYY>".
  2. **Summary stats row:** three stat cards: *Total spent* (₹, formatted with Indian digit grouping, e.g. ₹6,349.00), *Transactions* (a count), and *Top category* (a name).
  3. **Recent transactions:** a table with the columns Date, Description, Category (shown as a pill/badge) and Amount (₹, right-aligned). Show 5 to 8 sample rows.
  4. **Spending by category:** one row per category with its name, ₹ amount, and a horizontal bar whose width is that category's share of the total (an inline `style="width: N%"` is allowed only for the width).
  - Show an empty state ("No expenses yet") in the transactions and category sections if their lists are empty.
- **Modify:**
  - `templates/base.html`: in the signed-in navbar, make the user's name a link to `url_for('profile')` instead of a plain `<span>`. Load Lucide icons once (CDN script + `lucide.createIcons()`) before `main.js`.

## Files to change
- `app.py`: replace the `profile()` placeholder with the logged-in check plus `render_template("profile.html", ...)`, passing hardcoded sample data: a `user` dict (`name` from `session["user_name"]`, plus sample `email` and `member_since`), a `stats` dict, a `transactions` list and a `categories` list. Use the same categories and rupee amounts as `seed_db()` so the page looks realistic.
- `templates/base.html`: the navbar change above.

## Files to create
- `templates/profile.html`
- `static/css/profile.css`: page-specific styles, loaded through the `head` block. Use the `pf-` class prefix (mirroring `lp-` on the landing page).

## New dependencies
No new pip dependencies. Lucide icons are loaded from the unpkg CDN in `base.html` (per the `spendly-ui-designer` skill).

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterized queries only. This step should need no new SQL at all.
- Passwords are hashed with werkzeug. Nothing in this step touches passwords.
- Use CSS variables from `static/css/style.css` (`--ink*`, `--paper*`, `--accent*`, `--border*`, `--radius-*`, `--font-*`) and never hardcode hex values.
- All templates extend `base.html`.
- Keep the page's CSS in `static/css/profile.css` with the `pf-` prefix. Don't add profile styles to `style.css`.
- Display all money in rupees (₹) with two decimals.
- Sample data lives in the view function, not in the template, so a later step can swap it for real queries without touching the template.
- The page must be responsive: stat cards stack and the table scrolls horizontally on narrow screens (below 768px).
- Don't add a reusable `login_required` decorator. An inline `if not session.get("user_id")` check in `profile()` is enough for now.
- Follow `.claude/skills/frontend-design/SKILL.md` (`spendly-ui-designer`): 8px spacing grid, type scale 12/14/16/20/24/32, subtle card shadow only, row hover on tables, one Lucide icon per section heading and stat card.
- Leave every other placeholder route (`/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete`) untouched.

## Definition of done
- [ ] Visiting `/profile` while signed out redirects to `/login`.
- [ ] Signing in as `demo@spendly.com` / `demo123` lands on `/profile`, which shows the styled page instead of the placeholder string.
- [ ] The user info card shows the signed-in user's name and the correct initials in the avatar.
- [ ] The three stat cards show Total spent (with ₹), Transactions, and Top category.
- [ ] The recent transactions table shows the sample rows with ₹ amounts right-aligned and categories as badges.
- [ ] The spending-by-category section shows a bar for each category, with widths proportional to the amounts.
- [ ] Clicking the user's name in the navbar goes to `/profile`.
- [ ] The page uses the site's fonts and colors, and `profile.css` contains no hex color values.
- [ ] At a narrow browser width (about 375px), the layout stacks cleanly with no horizontal page overflow.
- [ ] Signing out and then visiting `/profile` redirects to `/login` again.
- [ ] Landing, register, login, terms and privacy pages still load, and the remaining placeholder routes return their placeholder strings.
- [ ] The app starts with `python app.py` without errors.
