"""Payment layer for BetterSave Today.

Handles the two legs of every automatic saving:

    1. charge_mobile_money()  - money leaves the user's MTN MoMo / Airtel Money
    2. transfer_to_bank()     - money lands in the user's BPR / GT Bank / Equity Bank account

In TEST_MODE (the default) both legs are SIMULATED: no real money moves, and
every call returns a fake reference number so you can build and test the whole
app. To go live you must replace the bodies of these two functions with the
official provider APIs and obtain regulatory approval - see the README section
"Important: real money" for the exact integration notes.
"""

import re
import secrets
from typing import Any, Dict, Tuple

import config

# Our banking partners (Rwanda).
BANKS: Dict[str, Dict[str, str]] = {
    'BPR': {'name': 'BPR Bank Rwanda Plc', 'short': 'BPR'},
    'GT Bank': {'name': 'Guaranty Trust Bank (Rwanda) Plc', 'short': 'GTB'},
    'Equity Bank': {'name': 'Equity Bank Rwanda Plc', 'short': 'EQB'},
}

# Mobile money channels we can deduct from.
MOMO_PROVIDERS: Dict[str, Dict[str, str]] = {
    'MTN MoMo': {'name': 'MTN Mobile Money', 'short': 'MTN'},
    'Airtel Money': {'name': 'Airtel Money Rwanda', 'short': 'AIR'},
}

CARD_RE = re.compile(r'^[0-9]{13,19}$')
PHONE_RE = re.compile(r'^(\+250|0)7[0-9]{8}$')


class PaymentError(Exception):
    """Raised when a payment-leg call cannot be completed."""


def _validate(phone: str, provider: str, bank: str, card_number: str, amount: float) -> None:
    """Format checks shared by both payment legs."""
    if amount is None or amount <= 0:
        raise PaymentError('Amount must be greater than zero.')
    if not PHONE_RE.fullmatch(phone):
        raise PaymentError('Invalid mobile money number.')
    if provider not in MOMO_PROVIDERS:
        raise PaymentError('Unknown mobile money provider.')
    if bank not in BANKS:
        raise PaymentError('Unknown bank.')
    if not CARD_RE.fullmatch(card_number):
        raise PaymentError('Invalid bank card number.')


def charge_mobile_money(phone: str, provider: str, amount: float) -> str:
    """Deduct `amount` RWF from a user's mobile money. Returns a reference.

    LIVE IMPLEMENTATION NOTES
    -------------------------
    * MTN MoMo: use the MTN MoMo Open API (https://momodeveloper.mtn.com) -
      request a "RequestToPay" with your subscription key, then confirm the
      final state via the payment status endpoint.
    * Airtel Money: use Airtel Africa's money API for the Rwanda market.
    * Alternative: route through an aggregator (Flutterwave, CinetPay,
      Kkiapay) that already supports MTN MoMo / Airtel Money in Rwanda.
    All of these need merchant credentials (Client ID, API key, certs) which
    must be supplied through environment variables - never hard-coded.
    """
    _validate(phone, provider, 'BPR', '5' * 16, amount)
    if not config.TEST_MODE:
        raise PaymentError(
            'Live mobile money charging is not configured. Set TEST_MODE=1 to '
            'use the sandbox, or connect an official provider API.'
        )
    short = MOMO_PROVIDERS[provider]['short']
    reference = f'MM-{short}-{secrets.token_hex(4).upper()}'
    config.logger.info(
        '[SANDBOX] Charged %s RWF from %s (%s) -> %s',
        amount, provider, phone, reference,
    )
    return reference


def transfer_to_bank(bank: str, card_number: str, amount: float) -> str:
    """Send `amount` RWF into a user's bank account. Returns a reference.

    LIVE IMPLEMENTATION NOTES
    -------------------------
    Each bank offers corporate / business API integrations:
    * BPR Bank, GT Bank and Equity Bank all have electronic banking APIs for
      corporate partners; you request sandbox credentials from the bank's
      business/IT department.
    * These flows normally use an account NUMBER + branch code, not the card
      number. The signup form collects the card number (as you asked); in
      production you would also collect the account number, or use the card
      token provided by the bank's payment gateway.
    * For card-based payments look at the bank's card processing partner
      (e.g. RSwitch / Visa / Mastercard gateway in Rwanda).
    """
    _validate('0788123456', 'MTN MoMo', bank, card_number, amount)
    if not config.TEST_MODE:
        raise PaymentError(
            'Live bank transfers are not configured. Set TEST_MODE=1 to use '
            'the sandbox, or connect the bank\'s API.'
        )
    short = BANKS[bank]['short']
    reference = f'BK-{short}-{secrets.token_hex(4).upper()}'
    config.logger.info(
        '[SANDBOX] Transferred %s RWF to %s (card ...%s) -> %s',
        amount, bank, card_number[-4:], reference,
    )
    return reference
def run_savings_cycle(user: Dict[str, Any], amount: float) -> Tuple[str, str]:
    """Execute one full automatic saving: mobile money -> bank.

    Returns (momo_reference, bank_reference).
    """
    momo_ref = charge_mobile_money(user['phone'], user['momo_provider'], amount)
    bank_ref = transfer_to_bank(user['bank_name'], user['bank_card_number'], amount)
    return momo_ref, bank_ref