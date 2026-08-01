"""
Meridian Trust Bank -- Teller Workstation (demo)
=================================================

A standalone Flask app that simulates the screen a bank teller uses to
process cash deposits and withdrawals. It exists so that an automation
agent (e.g. O2A) has a realistic, safe, *fictional* target application to
record against and later drive -- it is NOT connected to any real core
banking system and holds no real customer data.

Run it on its own:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5050

See README.md for notes on how an automation agent would fill in the
account number / amount / etc. fields on these forms.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_cors import CORS
app = Flask(__name__)
app.secret_key = "demo-only-not-for-production"
CORS(app, resources={r"/api/*": {"origins": "*"}})
CURRENT_TELLER = "Aisha Rahman"
CURRENT_BRANCH = "Meridian Trust Bank -- Riverside Branch (#0417)"

# ---------------------------------------------------------------------------
# In-memory "core banking" data. Resets every time the app restarts.
# ---------------------------------------------------------------------------
ACCOUNTS = {
    "1002340015": {"name": "John Mehta", "type": "Savings", "balance": 45230.00},
    "1005671122": {"name": "Priya Singh", "type": "Current", "balance": 128900.50},
    "1008903341": {"name": "Karan Verma", "type": "Savings", "balance": 3400.00},
    "1001120098": {"name": "Fatima Noor", "type": "Savings", "balance": 76500.75},
    "1009984412": {"name": "Rahul Deshpande", "type": "Current", "balance": 512340.00},
}

TRANSACTIONS: list[dict] = []


def find_account(acc_no: str) -> dict | None:
    return ACCOUNTS.get(acc_no.strip())


def record_transaction(kind: str, acc_no: str, amount: float, note: str) -> dict:
    account = ACCOUNTS[acc_no]
    txn = {
        "id": f"TXN-{uuid.uuid4().hex[:8].upper()}",
        "type": kind,
        "account_number": acc_no,
        "customer_name": account["name"],
        "amount": round(amount, 2),
        "note": note.strip(),
        "teller": CURRENT_TELLER,
        "branch": CURRENT_BRANCH,
        "timestamp": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "balance_after": round(account["balance"], 2),
    }
    TRANSACTIONS.insert(0, txn)
    return txn


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.context_processor
def inject_globals():
    initials = "".join(part[0] for part in CURRENT_TELLER.split()[:2]).upper()
    return {"teller_name": CURRENT_TELLER, "branch_name": CURRENT_BRANCH, "teller_initials": initials}


@app.route("/")
def dashboard():
    today = datetime.now().strftime("%d %b %Y")
    todays_txns = [t for t in TRANSACTIONS if t["timestamp"].startswith(today)]
    deposits_today = sum(t["amount"] for t in todays_txns if t["type"] == "deposit")
    withdrawals_today = sum(t["amount"] for t in todays_txns if t["type"] == "withdrawal")
    return render_template(
        "dashboard.html",
        recent_txns=TRANSACTIONS[:6],
        deposits_today=deposits_today,
        withdrawals_today=withdrawals_today,
        txn_count_today=len(todays_txns),
        account_count=len(ACCOUNTS),
    )


@app.route("/api/account/<acc_no>")
def api_account_lookup(acc_no):
    """Used by the page's JS (and, later, an automation agent) to resolve
    an account number to a customer name / balance before a transaction
    is submitted."""
    account = find_account(acc_no)
    if not account:
        return jsonify({"found": False}), 404
    return jsonify({
        "found": True,
        "name": account["name"],
        "type": account["type"],
        "balance": account["balance"],
    })


@app.route("/deposit", methods=["GET", "POST"])
def deposit():
    if request.method == "POST":
        acc_no = request.form.get("account_number", "").strip()
        note = request.form.get("note", "")
        try:
            amount = float(request.form.get("amount", "0"))
        except ValueError:
            amount = 0

        account = find_account(acc_no)
        if not account:
            flash("Account number not found. Please verify and try again.", "error")
            return render_template("deposit.html", form=request.form)
        if amount <= 0:
            flash("Enter a deposit amount greater than zero.", "error")
            return render_template("deposit.html", form=request.form)

        account["balance"] += amount
        txn = record_transaction("deposit", acc_no, amount, note)
        return redirect(url_for("receipt", txn_id=txn["id"]))

    return render_template("deposit.html", form={})


@app.route("/withdrawal", methods=["GET", "POST"])
def withdrawal():
    if request.method == "POST":
        acc_no = request.form.get("account_number", "").strip()
        note = request.form.get("note", "")
        try:
            amount = float(request.form.get("amount", "0"))
        except ValueError:
            amount = 0

        account = find_account(acc_no)
        if not account:
            flash("Account number not found. Please verify and try again.", "error")
            return render_template("withdrawal.html", form=request.form)
        if amount <= 0:
            flash("Enter a withdrawal amount greater than zero.", "error")
            return render_template("withdrawal.html", form=request.form)
        if amount > account["balance"]:
            flash(
                f"Insufficient funds. Available balance is "
                f"${account['balance']:,.2f}.",
                "error",
            )
            return render_template("withdrawal.html", form=request.form)

        account["balance"] -= amount
        txn = record_transaction("withdrawal", acc_no, amount, note)
        return redirect(url_for("receipt", txn_id=txn["id"]))

    return render_template("withdrawal.html", form={})


@app.route("/receipt/<txn_id>")
def receipt(txn_id):
    txn = next((t for t in TRANSACTIONS if t["id"] == txn_id), None)
    if not txn:
        flash("That transaction could not be found.", "error")
        return redirect(url_for("dashboard"))
    return render_template("receipt.html", txn=txn)


@app.route("/history")
def history():
    return render_template("history.html", txns=TRANSACTIONS)


if __name__ == "__main__":
    app.run(debug=True, port=5050)
