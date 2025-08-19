import re
from datetime import datetime
from typing import Any, Optional


# ========== STRING & TEXT TRANSFORMATIONS ==========

def strip(value: str) -> str:
    return value.strip() if isinstance(value, str) else value

def lstrip(value: str) -> str:
    return value.lstrip() if isinstance(value, str) else value

def rstrip(value: str) -> str:
    return value.rstrip() if isinstance(value, str) else value

def replace(value: str, old: str, new: str) -> str:
    return value.replace(old, new) if isinstance(value, str) else value

def remove_whitespace(value: str) -> str:
    return re.sub(r'\s+', '', value) if isinstance(value, str) else value

def normalize_whitespace(value: str) -> str:
    return re.sub(r'\s+', ' ', value).strip() if isinstance(value, str) else value

def truncate(value: str, length: int) -> str:
    return value[:length] if isinstance(value, str) else value

def split(value: str, delimiter: str = ' ') -> list:
    return value.split(delimiter) if isinstance(value, str) else value

def join(value: list, delimiter: str = ' ') -> str:
    return delimiter.join(value) if isinstance(value, list) else value


# ========== CASE FORMATTING ==========

def capitalize(value: str) -> str:
    return value.capitalize() if isinstance(value, str) else value

def title_case(value: str) -> str:
    return value.title() if isinstance(value, str) else value

def lower(value: str) -> str:
    return value.lower() if isinstance(value, str) else value

def upper(value: str) -> str:
    return value.upper() if isinstance(value, str) else value


# ========== TYPE CASTING ==========

def to_int(value: Any) -> Optional[int]:
    try:
        return int(float(value))
    except Exception:
        return None

def to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None

def to_bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ["true", "yes", "1"]
    return bool(value)


# ========== DATE HANDLING ==========

def parse_date(value: str, fmt: str = "%Y-%m-%d") -> Optional[datetime]:
    try:
        return datetime.strptime(value.strip(), fmt)
    except Exception:
        return None

def format_date(value: datetime, fmt: str = "%Y-%m-%d") -> str:
    return value.strftime(fmt) if isinstance(value, datetime) else str(value)


# ========== REGEX HELPERS ==========

def regex_extract(value: str, pattern: str) -> Optional[str]:
    if isinstance(value, str):
        match = re.search(pattern, value)
        return match.group(1) if match else None
    return value

def regex_replace(value: str, pattern: str, repl: str) -> str:
    return re.sub(pattern, repl, value) if isinstance(value, str) else value


# ========== CUSTOM CLEANUPS ==========

def trim_prefix(value: str, prefix: str) -> str:
    if isinstance(value, str) and value.startswith(prefix):
        return value[len(prefix):]
    return value

def trim_suffix(value: str, suffix: str) -> str:
    if isinstance(value, str) and value.endswith(suffix):
        return value[:-len(suffix)]
    return value

def remove_non_ascii(value: str) -> str:
    return ''.join(c for c in value if ord(c) < 128) if isinstance(value, str) else value

def remove_special_chars(value: str) -> str:
    return re.sub(r'[^\w\s]', '', value) if isinstance(value, str) else value


# ========== FALLBACKS ==========

def default(value: Any, fallback: Any) -> Any:
    return value if value not in [None, "", [], {}] else fallback



# ========== FUNCTION REGISTRY ==========

TRANSFORM_FUNCTIONS = {
    # Basic string
    "strip": strip,
    "lstrip": lstrip,
    "rstrip": rstrip,
    "replace": replace,
    "remove_whitespace": remove_whitespace,
    "normalize_whitespace": normalize_whitespace,
    "truncate": truncate,
    "split": split,
    "join": join,

    # Case
    "capitalize": capitalize,
    "title_case": title_case,
    "lower": lower,
    "upper": upper,

    # Type casting
    "to_int": to_int,
    "to_float": to_float,
    "to_bool": to_bool,

    # Dates
    "parse_date": parse_date,
    "format_date": format_date,

    # Regex
    "regex_extract": regex_extract,
    "regex_replace": regex_replace,

    # Custom cleanup
    "trim_prefix": trim_prefix,
    "trim_suffix": trim_suffix,
    "remove_non_ascii": remove_non_ascii,
    "remove_special_chars": remove_special_chars,

    # Fallbacks
    "default": default,
}
