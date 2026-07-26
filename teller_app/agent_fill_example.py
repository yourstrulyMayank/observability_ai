"""
agent_fill_example.py
======================

A minimal, standalone illustration of how an automation agent fills in
the teller app's forms -- by field *selector*, with values parsed from a
natural-language request, rather than by replaying literal keystrokes.

This is NOT part of the Flask app; it's a separate client that drives it
over HTTP, the same way O2A's Player would.

Requires:
    pip install playwright
    playwright install chromium

Usage:
    1. In one terminal:  python app.py            (starts the bank app)
    2. In another:       python agent_fill_example.py
"""
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:5050"

# In O2A, this dict is what the AI Planning Agent produces after reading
# the natural-language request ("Deposit $500 to account 1002340015")
# against the local LLM -- see core/agent.py in the O2A project.
REQUEST = {
    "workflow": "cash_deposit",
    "account_number": "1002340015",
    "amount": 500.00,
    "note": "Automated deposit via O2A agent",
}

# The parameterized workflow: which selector each field maps to. This is
# what gets saved once, at recording time, instead of raw keystrokes.
FIELD_MAP = {
    "account_number": "#account-number",
    "amount": "#amount",
    "note": "#note",
}


def run_cash_deposit(request: dict) -> str:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(f"{BASE_URL}/deposit")

        # Fill the account number first, then blur it so the page's own
        # lookup fires and the customer panel appears -- this doubles as
        # a live check that the account actually exists before we submit.
        page.fill(FIELD_MAP["account_number"], request["account_number"])
        page.locator(FIELD_MAP["account_number"]).blur()
        page.wait_for_selector("#customer-panel.visible", timeout=3000)

        page.fill(FIELD_MAP["amount"], str(request["amount"]))
        if request.get("note"):
            page.fill(FIELD_MAP["note"], request["note"])

        page.click("#submit-transaction")

        # Confirm success by checking where we landed, not by assuming.
        page.wait_for_url("**/receipt/*", timeout=3000)
        txn_id = page.url.rsplit("/", 1)[-1]

        browser.close()
        return txn_id


if __name__ == "__main__":
    txn_id = run_cash_deposit(REQUEST)
    print(f"Deposit completed. Transaction ID: {txn_id}")
