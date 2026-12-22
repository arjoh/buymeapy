import re
from urllib.parse import quote

# Accept one or two characters unless the whole ID is a dot segment.
# Longer IDs use the same alphabet, with the historical length limit.
ID_PATTERN = (
    r"^(?:[A-Za-z0-9_-][A-Za-z0-9._-]?|\.[A-Za-z0-9_-]"
    r"|[A-Za-z0-9._-]{3,128})$"
)


def validate_resource_id(value: int | str) -> int | str:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, str))
        or not re.fullmatch(ID_PATTERN, str(value))
    ):
        raise ValueError(f"Invalid Buy Me a Pie resource ID: {value!r}")
    return value


def resource_id_segment(value: int | str) -> str:
    return quote(str(validate_resource_id(value)), safe="")
