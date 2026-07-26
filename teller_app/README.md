# Meridian Trust Bank — Teller Workstation (demo)

A standalone Flask app that simulates a bank teller's screen for cash
deposits and withdrawals. It's a **fictional, self-contained demo** — no
real accounts, no real money, no connection to any core banking system —
built so an automation agent (like O2A) has a realistic target to record
against and drive.

## Run it

```bash
cd teller_app
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5050**. It runs entirely on its own; O2A (or
anything else) is a separate process that points at this URL.

### Demo accounts

| Account number | Customer         | Type    | Starting balance |
|-----------------|------------------|---------|-------------------|
| 1002340015      | John Mehta       | Savings | $45,230.00        |
| 1005671122      | Priya Singh      | Current | $128,900.50       |
| 1008903341       | Karan Verma      | Savings | $3,400.00         |
| 1001120098       | Fatima Noor      | Savings | $76,500.75        |
| 1009984412       | Rahul Deshpande  | Current | $512,340.00       |

All state is in-memory and resets when you restart the app.

---

## How would an agent actually fill in the details?

This is the part worth being precise about, because it's the one thing a
plain "record and replay" approach genuinely struggles with.

### The problem with literal replay

O2A's original recorder (`pynput` + `mss`) captures **literal keystrokes**.
If a teller records a deposit by typing `1002340015` into the account
field and `500.00` into the amount field, the raw recording is just: *"move
mouse here, click, type 1-0-0-2-3-4-0-0-1-5, tab, type 5-0-0-.-0-0, click
submit."* Replaying that verbatim will deposit exactly $500.00 into
account 1002340015 every single time — it can't be told to deposit $1,200
into a different account, because the recording never captured *which
field* those characters were meant for, only *what was physically typed*.

To make a recording reusable, the workflow has to be **parameterized**:
each typed value needs to be tagged with the field it belongs to
(`account_number`, `amount`, `note`, …) instead of stored as an opaque
string of keystrokes.

### Why this app is built the way it is

Because this is a normal server-rendered web page (not a native desktop
app), the right tool for that job changes too: instead of pixel
coordinates and raw key events, you target elements by **stable
selector** (`id` / `name` / `data-field`) using a browser-automation
library like **Playwright** or **Selenium**. That's far more robust than
coordinates — it survives window resizing, layout tweaks, and font
changes, all of which would silently break a coordinate-based replay.

Every field in this app carries that hook on purpose:

| Field                | Selector             | `data-field`      |
|-----------------------|-----------------------|--------------------|
| Account number         | `#account-number`     | `account_number`   |
| Deposit/withdrawal amount | `#amount`           | `amount`           |
| Note                   | `#note`               | `note`             |
| Submit button           | `#submit-transaction` | —                  |

There's also a small JSON API, `GET /api/account/<acc_no>`, that returns
the customer's name/type/balance — the same endpoint the page's own JS
uses to populate the "customer panel" after you type an account number
and tab out. An agent can call this first to validate an account exists
(and that a withdrawal won't overdraw it) *before* it ever touches the
form.

### The end-to-end flow

1. **Request comes in**: *"Deposit $500 to account 1002340015."*
2. **The LLM extracts structured fields** from that sentence:
   ```json
   { "workflow": "cash_deposit", "account_number": "1002340015", "amount": 500.00, "note": "" }
   ```
3. **The agent selects the matching parameterized workflow** — e.g. a
   template saved earlier as `{"selector": "#account-number", "field":
   "account_number"}, {"selector": "#amount", "field": "amount"}, ...`
   instead of a fixed string of keystrokes.
4. **A browser driver fills each field by selector**, using the value
   from step 2, and submits — see `agent_fill_example.py` below for a
   working version of this.
5. **The result is verified**, not just assumed: the agent checks it
   landed on `/receipt/<id>` (success) rather than being handed the form
   back with a flashed error (`.alert-error` — insufficient funds, bad
   account number, etc.), and logs the transaction ID for audit.

### Example: filling the form programmatically

`agent_fill_example.py` (included in this folder) shows this concretely
with Playwright. It's a minimal, standalone illustration — not part of
the Flask app itself:

```bash
pip install playwright
playwright install chromium
python agent_fill_example.py
```

It drives exactly the fields listed above: types the account number,
waits for the customer panel to confirm the account was found, types the
amount, and submits — then reads back the confirmation.

### Two ways to wire this into O2A specifically

- **UI replay (closest to how O2A works today)**: teach the recorder to
  tag each keystroke burst with the selector of the focused element (the
  browser exposes this trivially via `document.activeElement`), store
  the workflow as a list of `(selector, field_name)` steps instead of
  raw characters, and swap the player's `pynput` typing for
  `page.fill(selector, value)` calls. The agent still visibly drives the
  same screen a teller uses — good for audit and for handling anything
  the form's own client-side validation does (like the balance check on
  the withdrawal page).
- **Direct API calls**: skip the UI and have the agent `POST` straight to
  `/deposit` or `/withdrawal`. It's faster and doesn't depend on page
  layout at all, but it bypasses the "watch a human, replay what they
  did" model, so it needs its own review — this is a bigger step, and
  the guardrails from the architecture deck (transaction limits,
  maker-checker, audit logging, human hand-off on low confidence) matter
  even more once the agent is talking straight to the backend.

Either way, the key change from the original recorder is the same:
**store *which field* a value belongs to, not just the literal characters
that were typed.**
