
import hashlib
import hmac
import json
import time
import re
from urllib.parse import parse_qsl

class InvalidInitData(Exception):
    """Raised when Eitaa initData is invalid or expired."""

def validate_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 3600,
) -> dict:
    if not init_data or not bot_token:
        raise InvalidInitData("Missing authentication data.")

    try:
        pairs = parse_qsl(
            init_data,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=100,
        )
    except ValueError as exc:
        raise InvalidInitData("Malformed initData.") from exc

    if len(dict(pairs)) != len(pairs):
        raise InvalidInitData("Duplicate initData fields.")

    data = dict(pairs)
    received_hash = data.pop("hash", None)

    if not received_hash:
        raise InvalidInitData("Missing initData hash.")

    data_check_string = "\n".join(
        f"{key}={value}"
        for key, value in sorted(data.items())
    )

    secret_key = hmac.new(
        key=b"WebAppData",
        msg=bot_token.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()

    calculated_hash = hmac.new(
        key=secret_key,
        msg=data_check_string.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise InvalidInitData("Invalid initData signature.")

    auth_date_value = data.get("auth_date")

    if not auth_date_value or not re.fullmatch(r"[0-9]+", auth_date_value):
        raise InvalidInitData("Invalid authentication date.")

    auth_date = int(auth_date_value)

    current_time = int(time.time())

    if auth_date > current_time + 30:
        raise InvalidInitData("Authentication date is in the future.")

    if current_time - auth_date > max_age_seconds:
        raise InvalidInitData("Authentication data has expired.")

    if "user" not in data:
        raise InvalidInitData("User information is missing.")

    try:
        user_data = json.loads(data["user"])
    except (TypeError, json.JSONDecodeError) as exc:
        raise InvalidInitData("Invalid user information.") from exc

    if (
        not isinstance(user_data, dict)
        or type(user_data.get("id")) is not int
        or user_data["id"] <= 0
    ):
        raise InvalidInitData("Invalid Eitaa user ID.")

    data["user"] = user_data

    return data
