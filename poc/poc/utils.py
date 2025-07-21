"""General utility functions for configuration loading, URL handling, selector parsing, and Redis record extraction for Scrapy spiders."""
import json
import re
from typing import Any, Callable, Dict, List, Optional, Union

import validators
import yaml
from poc.logging_config import generic_logger


def get_headers_for_level(level_config: Dict[str, Any], default_headers: Optional[Dict[str, str]]) -> Dict[str, str]:
    """
    Get headers for a given config level, falling back to default headers.
    Args:
        level_config (Dict[str, Any]): The config for the current level.
        default_headers (Optional[Dict[str, str]]): Default headers to use if not specified in level_config.
    Returns:
        Dict[str, str]: The headers to use for the request.
    """
    return level_config.get("headers") or default_headers or {}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load the YAML configuration file.
    Args:
        path (Optional[str]): Path to the YAML file.
    Returns:
        Dict[str, Any]: The loaded configuration as a dictionary.
    """
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def convert_absolute_url(url: str, response: Any) -> str:
    """
    Ensure the given URL is absolute. If it's relative, convert it using response.urljoin().
    Args:
        url (str): The URL to convert.
        response (Any): The Scrapy response object.
    Returns:
        str: The absolute URL.
    """
    if url and not url.startswith("http"):
        return response.urljoin(url)
    return url


def is_url_field(value: Any) -> bool:
    """
    Determine if a value is a URL or URL-like string.
    Args:
        value (Any): The value to check.
    Returns:
        bool: True if the value is a URL or URL-like, False otherwise.
    """
    value = str(value)
    return validators.url(value) or ("/" in value and " " not in value)


def merge_dicts(d1: Dict[str, Any], d2: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge d2 into d1 recursively.
    Args:
        d1 (Dict[str, Any]): The base dictionary.
        d2 (Dict[str, Any]): The dictionary to merge into d1.
    Returns:
        Dict[str, Any]: The merged dictionary.
    """
    for k, v in d2.items():
        if k in d1 and isinstance(d1[k], dict) and isinstance(v, dict):
            merge_dicts(d1[k], v)
        else:
            d1[k] = v
    return d1


def extract_and_filter_records(
    redis_client: Any,
    redis_hash_key: str,
    fields_to_include: Optional[List[str]] = None,
    logger: Optional[Any] = None
) -> List[Dict[str, Any]]:
    """
    Extract all items from Redis and filter them to include only specific fields if provided.
    If no fields are provided, all fields will be included.
    Args:
        redis_client (Any): The Redis client instance.
        redis_hash_key (str): The Redis hash key to extract from.
        fields_to_include (Optional[List[str]]): Fields to include in the output.
        logger (Optional[Any]): Logger for error reporting.
    Returns:
        List[Dict[str, Any]]: The filtered records.
    """
    raw_records = redis_client.hgetall(redis_hash_key)
    apply_filter = bool(fields_to_include)
    filtered_records = []

    for redis_field_key, redis_value in raw_records.items():
        try:
            record = json.loads(redis_value)

            if apply_filter:
                record = {key: value for key,
                          value in record.items() if key in fields_to_include}

            filtered_records.append(record)
        except Exception as e:
            if logger:
                logger.error(
                    f"Error parsing Redis field {redis_field_key}: {e}")

    return filtered_records

def is_selector(expr: str) -> bool:
        e = expr.strip().lower()
        return e.startswith("xpath(") or e.startswith("css(") or e.startswith("regex(")

def parse_selector_expression(
    expr: str,
    container: Any,
    default_type: str = "xpath"
) -> Any:
    """
    Parses and evaluates a selector expression like 'xpath("//div")', 'css(".title")', or 'regex("\\d+")'.
    Defaults to xpath if no prefix is given.
    Returns an object with a `.get(default)` method for compatibility.
    Args:
        expr (str): The selector expression.
        container (Any): The selector or response to apply the expression to.
        default_type (str): The default selector type if not specified.
    Returns:
        Any: The selector result or a Wrapper with .get()/.getall().
    """
    class Wrapper:
        def __init__(self, results):
            self.results = results

        def get(self, default=""):
            return self.results[0] if self.results else default

        def getall(self):
            return self.results

        def __len__(self):
            return len(self.results)

    if not expr:
        return Wrapper([])

    expr = expr.strip()
    match = re.match(r"^(xpath|css|regex)\((.*)\)$", expr, re.IGNORECASE)
    if match:
        selector_type, inner_expr = match.groups()
        selector_type = selector_type.lower()
        inner_expr = inner_expr.strip().strip('"\'')
    else:
        selector_type, inner_expr = default_type.lower(), expr

    if selector_type == "xpath":
        return container.xpath(inner_expr)
    elif selector_type == "css":
        return container.css(inner_expr)
    elif selector_type == "regex":
        html = container.get() if hasattr(container, "get") else str(container)
        matches = re.findall(inner_expr, html)
        generic_logger.debug(
            f"[REGEX DEBUG] Pattern: {inner_expr} | Matches found: {matches}")
        return Wrapper(matches)
    else:
        raise ValueError(f"Unsupported selector type: {selector_type}")


def build_from_url_template(container, raw: str, response_url: str) -> str:
    """
    Build a URL by concatenating literal fragments and selector expressions, split on '+'.
    """
    # 1) split into fragments
    frags = [f.strip() for f in re.split(r"\s*\+\s*", raw.strip()) if f.strip()]
    parts = []
    for frag in frags:
        # strip optional surrounding quotes
        token = re.sub(r'^(["\'])(.*)\1$', r"\2", frag)
        if is_selector(token):
            val = parse_selector_expression(token, container).get(default="").strip()
            if not val:
                generic_logger.warning(f"[URL_BUILDER] Selector {token!r} returned nothing")
            parts.append(val)
        else:
            parts.append(token)

    dynamic = "".join(parts)
    # 2) pick branch
    lower = dynamic.lower()
    if lower.startswith("http://") or lower.startswith("https://"):
        return dynamic
    if dynamic.startswith("/"):
        # root-relative
        return convert_absolute_url(dynamic, container.response)  # or pass in response instead of container
    # query-only → attach to base
    base = response_url.split("?", 1)[0]
    if dynamic.startswith("?"):
        return f"{base}{dynamic}"
    return f"{base}?{dynamic}"