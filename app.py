"""BetterSave Today - automatic savings backend for Rwanda.

This version keeps only the savings-related functionality from the original
file and removes the lost-document functionality.
"""

import logging
import os
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

import mysql.connector
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

import auth
import config
import db
import payments


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("bettersave_today")

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = config.SECRET_KEY
CORS(app)

DB_HOST = os.environ.get("DB_HOST", getattr(config, "DB_HOST", "127.0.0.1"))
DB_USER = os.environ.get("DB_USER", getattr(config, "DB_USER", "root"))
DB_PASSWORD = os.environ.get("DB_PASSWORD", getattr(config, "DB_PASSWORD", ""))
DB_NAME = os.environ.get("DB_NAME", getattr(config, "DB_NAME", "savings_db"))
HOST = os.environ.get("FLASK_HOST", getattr(config, "HOST", "0.0.0.0"))
PORT = int(os.environ.get("FLASK_PORT", getattr(config, "PORT", 5000)))
DEBUG = os.environ.get(
    "FLASK_DEBUG", str(getattr(config, "DEBUG", False))
).lower() in ("1", "true", "yes", "on")


def json_error(message: str, status: int = 400):
    """Return a consistent JSON error response."""
    return jsonify({"success": False, "message": message}), status


def mask_card(card_number: Any) -> str:
    """Show only the last four digits of a bank card number."""
    card = str(card_number or "")
    return "****" + card[-4:] if card else ""


def get_db_connection():
    """Get a database connection using the shared database module."""
    return db.get_db_connection()


# ---------------------------------------------------------------------------
# Pages (these were missing - without them Flask had nothing to serve at
# "/", "/about", "/signup" etc. and every page 404'd, which is also why no
# styling ever showed up: the HTML that links to style.css was never sent.)
# ---------------------------------------------------------------------------
@app.route("/")
def homepage():
    return render_template("index.html", active="home", title="Home")


@app.route("/about")
def about_page():
    return render_template("about.html", active="about", title="About Us")


@app.route("/vision")
def vision_page():
    return render_template("vision.html", active="vision", title="Our Vision")


@app.route("/partners")
def partners_page():
    return render_template(
        "partners.html", active="partners", title="Our Partners",
        banks=payments.BANKS, momo=payments.MOMO_PROVIDERS,
    )


@app.route("/signup")
def signup_page():
    return render_template(
        "signup.html", active="signup", title="Sign Up",
        banks=payments.BANKS, momo=payments.MOMO_PROVIDERS,
    )


@app.route("/login")
def login_page():
    return render_template("login.html", active="login", title="Login")


@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html", active="dashboard", title="Dashboard")


@app.route("/api/health", methods=["GET"])
def health():
    """Check whether the API and database are available."""
    db_status = "down"
    conn = None
    try:
        conn = get_db_connection()
        conn.ping(reconnect=True, attempts=1, delay=0)
        db_status = "up"
    except mysql.connector.Error as err:
        logger.warning("Health check failed: %s", err)
    finally:
        if conn is not None:
            conn.close()

    return jsonify({"status": "ok", "database": db_status})


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

@app.route("/api/auth/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}
    payload, errors = auth.validate_signup(data)

    if errors:
        return json_error(" ".join(errors), 400)

    try:
        user_id = auth.create_user(payload)
    except ValueError as err:
        return json_error(str(err), 409)

    token = auth.issue_token(user_id)

    user = {
        "id": user_id,
        "fullName": payload["full_name"],
        "email": payload["email"],
        "phone": payload["phone"],
        "momoProvider": payload.get("momo_provider"),
        "bankName": payload.get("bank_name"),
        "bankCardNumber": mask_card(payload.get("bank_card_number")),
    }

    return jsonify(
        {
            "success": True,
            "message": "Account created. Welcome to BetterSave Today!",
            "token": token,
            "user": user,
        }
    )


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = auth.find_user_by_email(email) if email else None

    if not user or not auth.check_password(user, password):
        return json_error("Invalid email or password.", 401)

    token = auth.issue_token(user["id"])

    return jsonify(
        {
            "success": True,
            "message": "Welcome back!",
            "token": token,
            "user": {
                "id": user["id"],
                "fullName": user["full_name"],
                "email": user["email"],
                "phone": user["phone"],
                "momoProvider": user.get("momo_provider"),
                "bankName": user.get("bank_name"),
                "bankCardNumber": mask_card(user.get("bank_card_number")),
            },
        }
    )


@app.route("/api/auth/logout", methods=["POST"])
@auth.require_auth
def logout():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return json_error("Authorization token is missing.", 401)

    token = header[7:].strip()
    auth.revoke_token(token)
    return jsonify({"success": True, "message": "Logged out."})


# ---------------------------------------------------------------------------
# Savings plans
# ---------------------------------------------------------------------------


def validate_savings_plan(data: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Validate and clean data for a new savings plan."""
    errors: List[str] = []

    try:
        amount = Decimal(str(data.get("amount", "")))
    except (InvalidOperation, ValueError, TypeError):
        amount = Decimal("0")

    frequency = (data.get("frequency") or "").strip().lower()
    day_of_month = data.get("dayOfMonth")

    if amount <= 0:
        errors.append("Amount must be greater than zero.")

    if frequency not in ("daily", "weekly", "monthly"):
        errors.append("Choose a frequency: daily, weekly, or monthly.")

    if frequency == "monthly":
        try:
            day_of_month = int(day_of_month)
            if not 1 <= day_of_month <= 31:
                errors.append("Day of month must be between 1 and 31.")
        except (TypeError, ValueError):
            errors.append("Day of month must be a number between 1 and 31.")
    else:
        day_of_month = None

    if errors:
        return None, errors

    return {
        "amount": amount,
        "frequency": frequency,
        "day_of_month": day_of_month,
    }, []


@app.route("/api/plans", methods=["POST"])
@auth.require_auth
def create_plan():
    data = request.get_json(silent=True) or {}
    payload, errors = validate_savings_plan(data)

    if errors:
        return json_error(" ".join(errors), 400)

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO savings_plans
                (user_id, amount, frequency, day_of_month, active)
            VALUES (%s, %s, %s, %s, 1)
            """,
            (
                auth.g.user["id"],
                payload["amount"],
                payload["frequency"],
                payload["day_of_month"],
            ),
        )
        conn.commit()

        return jsonify(
            {
                "success": True,
                "message": (
                    f"Plan created: save {payload['amount']} RWF "
                    f"{payload['frequency']}."
                ),
                "planId": cursor.lastrowid,
            }
        )

    except mysql.connector.Error:
        if conn is not None:
            conn.rollback()
        logger.exception("Failed to create savings plan")
        return json_error("Could not create the savings plan. Please try again later.", 500)

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


@app.route("/api/dashboard", methods=["GET"])
@auth.require_auth
def dashboard_data():
    """Return the user's savings balance, plans, and recent transactions."""
    user_id = auth.g.user["id"]
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, full_name, email, phone, momo_provider,
                   bank_name, bank_card_number
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )
        user = cursor.fetchone()

        if user is None:
            return json_error("User account was not found.", 404)

        cursor.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS balance
            FROM transactions
            WHERE user_id = %s
              AND kind = 'savings'
              AND status = 'completed'
            """,
            (user_id,),
        )
        balance_row = cursor.fetchone() or {"balance": 0}
        balance = float(balance_row["balance"] or 0)

        cursor.execute(
            """
            SELECT id, amount, frequency, day_of_month, active, created_at
            FROM savings_plans
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (user_id,),
        )
        plans = cursor.fetchall()

        cursor.execute(
            """
            SELECT id, amount, kind, status, momo_reference,
                   bank_reference, message, created_at
            FROM transactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (user_id,),
        )
        transactions = cursor.fetchall()

        user["bank_card_number"] = mask_card(user.get("bank_card_number"))

        return jsonify(
            {
                "success": True,
                "user": user,
                "balance": balance,
                "plans": plans,
                "transactions": transactions,
                "testMode": config.TEST_MODE,
            }
        )

    except mysql.connector.Error:
        logger.exception("Failed to load dashboard")
        return json_error("Could not load your dashboard. Please try again later.", 500)

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# Automatic savings
# ---------------------------------------------------------------------------

@app.route("/api/savings/run", methods=["POST"])
@auth.require_auth
def run_savings():
    """Run one savings cycle for every active plan belonging to the user."""
    user_id = auth.g.user["id"]
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, amount, frequency, day_of_month
            FROM savings_plans
            WHERE user_id = %s AND active = 1
            """,
            (user_id,),
        )
        plans = cursor.fetchall()

        if not plans:
            return json_error("Create a savings plan first.", 400)

        cursor.execute(
            """
            SELECT full_name, phone, momo_provider, bank_name, bank_card_number
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )
        user = cursor.fetchone()

        if user is None:
            return json_error("User account was not found.", 404)

        results = []

        for plan in plans:
            try:
                momo_ref, bank_ref = payments.run_savings_cycle(
                    user, float(plan["amount"])
                )

                cursor.execute(
                    """
                    INSERT INTO transactions
                        (user_id, amount, kind, status,
                         momo_reference, bank_reference, message)
                    VALUES (%s, %s, 'savings', 'completed', %s, %s, %s)
                    """,
                    (
                        user_id,
                        plan["amount"],
                        momo_ref,
                        bank_ref,
                        f"Plan #{plan['id']} - automatic saving completed.",
                    ),
                )
                conn.commit()

                results.append(
                    {
                        "planId": plan["id"],
                        "amount": float(plan["amount"]),
                        "momoReference": momo_ref,
                        "bankReference": bank_ref,
                        "status": "completed",
                    }
                )

            except payments.PaymentError as err:
                conn.rollback()
                results.append(
                    {
                        "planId": plan["id"],
                        "amount": float(plan["amount"]),
                        "status": "failed",
                        "message": str(err),
                    }
                )

        return jsonify(
            {
                "success": True,
                "message": "Savings cycle finished.",
                "results": results,
            }
        )

    except mysql.connector.Error:
        if conn is not None:
            conn.rollback()
        logger.exception("Failed to run savings cycle")
        return json_error("Could not run the savings cycle. Please try again later.", 500)

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# Partner API
# ---------------------------------------------------------------------------

@app.route("/api/v1/health", methods=["GET"])
def api_health():
    return jsonify(
        {
            "status": "ok",
            "testMode": config.TEST_MODE,
            "banks": list(payments.BANKS),
        }
    )


@app.route("/api/v1/partners", methods=["POST"])
def register_partner():
    """Issue an API key to a partner."""
    data = request.get_json(silent=True) or {}
    partner_name = (data.get("partnerName") or "").strip()

    if not partner_name:
        return json_error("partnerName is required.", 400)

    if len(partner_name) > 150:
        return json_error("partnerName is too long.", 400)

    api_key = auth.issue_api_key(partner_name)

    return jsonify(
        {
            "success": True,
            "partnerName": partner_name,
            "apiKey": api_key,
            "message": "Store this key securely. Send it in the X-API-Key header.",
        }
    )


@app.route("/api/v1/transactions", methods=["GET"])
@auth.require_api_key
def partner_transactions():
    """Return recent completed savings transactions to authenticated partners."""
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT t.id, t.amount, t.status, t.momo_reference,
                   t.bank_reference, t.created_at, u.bank_name
            FROM transactions AS t
            JOIN users AS u ON u.id = t.user_id
            WHERE t.status = 'completed'
            ORDER BY t.created_at DESC
            LIMIT 20
            """
        )
        rows = cursor.fetchall()

        return jsonify(
            {
                "success": True,
                "partner": auth.g.partner,
                "transactions": rows,
            }
        )

    except mysql.connector.Error:
        logger.exception("Failed to load partner transactions")
        return json_error("Could not load transactions.", 500)

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def not_found(_error):
    return json_error("Endpoint not found.", 404)


@app.errorhandler(405)
def method_not_allowed(_error):
    return json_error("Method not allowed.", 405)


@app.errorhandler(500)
def internal_error(_error):
    return json_error("Internal server error. Please try again later.", 500)


if __name__ == "__main__":
    if not DB_PASSWORD:
        logger.warning("DB_PASSWORD is not set; using an empty password.")

    if not config.TEST_MODE:
        logger.warning(
            "TEST_MODE is OFF. Money will only move when live provider "
            "credentials are connected in payments.py."
        )

    db.init_db()
    app.run(host=HOST, port=PORT, debug=DEBUG)