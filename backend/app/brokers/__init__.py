"""Broker factory: resolve a BrokerClient from a stored BrokerAccount."""
from __future__ import annotations

import json

from ..config import get_settings
from ..crypto import decrypt
from ..models import BrokerAccount
from .alice_blue import AliceBlueBroker
from .base import BrokerClient, BrokerError, OrderRequest, OrderResult
from .dhan import DhanAdapter
from .kotak_neo import KotakNeoBroker
from .paper import PaperBroker

__all__ = [
    "BrokerClient",
    "BrokerError",
    "OrderRequest",
    "OrderResult",
    "PaperBroker",
    "build_broker",
    "PROVIDERS",
]

PROVIDERS = {
    "paper": {
        "label": "Paper (simulated)",
        "supports_live": False,
        "config_fields": [],
        "secret_fields": [],
    },
    "kotak_neo": {
        "label": "Kotak Neo",
        "supports_live": True,
        "config_fields": ["mobile", "ucc", "environment", "exchange_segment"],
        "secret_fields": ["consumer_key", "consumer_secret", "access_token", "mpin"],
    },
    "alice_blue": {
        "label": "Alice Blue (ANT)",
        "supports_live": True,
        "config_fields": ["user_id"],
        "secret_fields": ["api_key"],
    },
    "dhan": {
        "label": "Dhan (DhanHQ v2)",
        "supports_live": True,
        "config_fields": ["client_id"],
        "secret_fields": ["client_id", "access_token"],
    },
}


def _load_secrets(account: BrokerAccount) -> dict:
    if not account.secrets_enc:
        return {}
    try:
        return json.loads(decrypt(account.secrets_enc))
    except ValueError:
        raise BrokerError("Stored broker credentials could not be decrypted.")


def build_broker(account: BrokerAccount | None) -> BrokerClient:
    """Build a broker client for the active account.

    A live adapter is used ONLY when live trading is truly enabled (global switch
    AND the account's live flag). A connected-but-not-live account still routes
    through PaperBroker, so connecting a broker never breaks paper trading and a
    real order can never slip through unintentionally.
    """
    if account is None or account.provider == "paper":
        return PaperBroker()

    settings = get_settings()
    live_enabled = bool(settings.allow_live_trading and account.live_enabled)
    if not live_enabled:
        return PaperBroker()

    secrets = _load_secrets(account)
    if account.provider == "kotak_neo":
        return KotakNeoBroker(account.config, secrets, live_enabled)
    if account.provider == "alice_blue":
        return AliceBlueBroker(account.config, secrets, live_enabled)
    if account.provider == "dhan":
        return DhanAdapter(account.config, secrets, live_enabled)
    raise BrokerError(f"Unknown broker provider '{account.provider}'.")
