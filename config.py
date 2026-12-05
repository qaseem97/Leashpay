"""Central configuration. All secrets come from .env (never commit it)."""
import os

from dotenv import load_dotenv

load_dotenv()

# LLM (shopping agent + intent check). Without a key, LeashPay falls back to
# deterministic heuristics so the demo never breaks.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Tried in order when the main model is busy (503/429) or fails; comma-separated
GEMINI_FALLBACK_MODELS = [m.strip() for m in
                          os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash,gemini-3.1-flash-lite").split(",")
                          if m.strip()]

# Stripe (main payment rail, test mode only: sk_test_...)
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")

# Open Bank Project sandbox (second rail)
OBP_BASE_URL = os.getenv("OBP_BASE_URL", "https://apisandbox.openbankproject.com")
OBP_USERNAME = os.getenv("OBP_USERNAME", "")
OBP_PASSWORD = os.getenv("OBP_PASSWORD", "")
OBP_CONSUMER_KEY = os.getenv("OBP_CONSUMER_KEY", "")
OBP_API_VERSION = os.getenv("OBP_API_VERSION", "v5.1.0")
# Accounts used for the OBP rail (fill once mentors give test accounts)
OBP_BANK_ID = os.getenv("OBP_BANK_ID", "")
OBP_ACCOUNT_ID = os.getenv("OBP_ACCOUNT_ID", "")
OBP_TO_BANK_ID = os.getenv("OBP_TO_BANK_ID", "")
OBP_TO_ACCOUNT_ID = os.getenv("OBP_TO_ACCOUNT_ID", "")
OBP_VIEW_ID = os.getenv("OBP_VIEW_ID", "owner")
# Optional: reuse an existing counterparty for the merchant instead of creating one per mandate
OBP_COUNTERPARTY_ID = os.getenv("OBP_COUNTERPARTY_ID", "")
# Max number of payments the bank allows on a mirrored mandate
OBP_MAX_TRANSACTIONS = int(os.getenv("OBP_MAX_TRANSACTIONS", "10"))

# HMAC secret used to sign spending mandates
MANDATE_SECRET = os.getenv("MANDATE_SECRET", "dev-only-change-me")

# SQLite file for the hash-chained audit log
AUDIT_DB = os.getenv("AUDIT_DB", "leashpay_audit.db")
USERS_DB = os.getenv("USERS_DB", "leashpay_users.db")

# Base URL the phone uses to reach this app (leave empty to auto-detect the LAN IP)
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")

# Thresholds
ASK_THRESHOLD = 0.7          # ask the user when the cart uses >70% of the budget
INTENT_BLOCK_BELOW = 0.6     # block when intent match is below this
INTENT_ASK_BELOW = 0.8       # ask when intent match is between block and this
VELOCITY_WINDOW_S = 60       # payments within this window count as "fast"
DUPLICATE_WINDOW_S = 600     # same cart again within 10 min = possible duplicate
