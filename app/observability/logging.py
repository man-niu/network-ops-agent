from typing import Any


SENSITIVE_NAMES = ("key", "token", "authorization", "base64", "image")


def sanitize_log_value(value: Any, field_name: str = "") -> Any:
    if any(name in field_name.lower() for name in SENSITIVE_NAMES):
        return "***"
    if isinstance(value, dict):
        return {key: sanitize_log_value(item, key) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_log_value(item, field_name) for item in value]
    return value
