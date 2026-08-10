"""Configuration for the Turizigame savings app.

Every setting is read from environment variables so you never edit code to
change configuration. In PowerShell, set them before running the app, e.g.:

    $env:DB_PASSWORD='Admin@@007'
    $env:TEST_MODE='1'
    py app.py
"""

import logging
import os

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger('turizigame')

# --- Database ---------------------------------------------------------------
DB_HOST = os.environ.get('DB_HOST', '127.0.0.1')
DB_USER = os.environ.get('DB_USER', 'root')
DB_PASSWORD = os.environ.get('DB_PASSWORD', '')      # set this in production!
DB_NAME = os.environ.get('DB_NAME', 'savings_db')

# --- Server -----------------------------------------------------------------
HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
try:
    PORT = int(os.environ.get('FLASK_PORT', '5000'))
except ValueError:
    logger.warning('FLASK_PORT is not a number; falling back to 5000.')
    PORT = 5000
DEBUG = os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true', 'yes', 'on')

# --- Security ---------------------------------------------------------------
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-only-change-me')
# Login tokens last this many days before the user must log in again.
try:
    TOKEN_TTL_DAYS = int(os.environ.get('TOKEN_TTL_DAYS', '30'))
except ValueError:
    logger.warning('TOKEN_TTL_DAYS is not a number; falling back to 30.')
    TOKEN_TTL_DAYS = 30

# --- Payments ---------------------------------------------------------------
# When TEST_MODE is on, mobile-money charges and bank transfers are SIMULATED
# (no real money moves). Real integrations need provider credentials plus
# regulatory approval - see README "Important: real money" section.
TEST_MODE = os.environ.get('TEST_MODE', '1').lower() in ('1', 'true', 'yes', 'on')