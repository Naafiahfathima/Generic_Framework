"""General utility functions for configuration loading, URL handling, selector parsing, and Redis record extraction for Scrapy spiders."""
import json
import re
from typing import Any, Callable, Dict, List, Optional, Union

import jmespath
import validators
import yaml
from poc.helpers.transformation_utils import TRANSFORM_FUNCTIONS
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
    with open(path, 'r', encoding="utf-8") as f:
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

def parse_selector_expression(expr: Union[str, List[str]], container, default_type: str = "xpath"):
    class Wrapper:
        def __init__(self, results):
            self.results = results if isinstance(results, list) else [results]

        def get(self, default=""):
            if not self.results:
                return default
            val = self.results[0]

            # SelectorList → string
            if hasattr(val, "getall"):
                return "".join(val.getall()) or default

            # Selector → prefer its text(), then fallback to .get()
            if hasattr(val, "xpath"):
                texts = val.xpath("text()").getall()
                try:
                    out = "".join(texts) if texts else (val.get() or "")
                except TypeError:
                    out = "".join(texts) if texts else (val.get() or "")
                return out

            # plain string or other types
            return val if isinstance(val, str) else (str(val) if val is not None else default)

        def getall(self):
            return self.results

        def __iter__(self):
            return iter(self.results)

        def __len__(self):
            return len(self.results)

        def __repr__(self):
            return repr(self.results)

    def evaluate_expression(expr_str, container_input):
        expr_str = expr_str.strip()

        prefix_match = re.match(r"^(xpath|css|regex|json)\(", expr_str, re.IGNORECASE)
        if prefix_match:
            selector_type = prefix_match.group(1).lower()
            opening = prefix_match.end() - 1  
            depth = 1
            i = opening + 1

            while i < len(expr_str) and depth > 0:
                if expr_str[i] == "(":
                    depth += 1
                elif expr_str[i] == ")":
                    depth -= 1
                i += 1
            
            inner_expr = expr_str[opening + 1 : i - 1].strip().strip('"\'')
            transform_part = expr_str[i:]
        else:
            selector_type, inner_expr = default_type.lower(), expr_str
            transform_part = ""

        
        results = []

        if selector_type == "xpath":
            results = container_input.xpath(inner_expr)

        elif selector_type == "css":
            results = container_input.css(inner_expr)

        elif selector_type == "regex":
            html = container_input.get() if hasattr(container_input, "get") else str(container_input)
            cleaned_pattern = inner_expr.strip()
            generic_logger.info(f"[REGEX PARSE] Cleaned pattern: {cleaned_pattern}")
            try:
                pattern = re.compile(cleaned_pattern)
                matches = pattern.findall(html)
                generic_logger.info(f"[REGEX MATCHES] Pattern: {cleaned_pattern} | Matches: {matches}")
                results = matches if matches else []
            except Exception as e:
                generic_logger.error(f"[REGEX ERROR] Pattern compile failed: {cleaned_pattern!r} | {e}")
                results = []

        elif selector_type == "json":
            try:
                if isinstance(container_input, str):
                    data = json.loads(container_input)
                elif hasattr(container_input, "get") and not isinstance(container_input, (dict, list)):
                    data = json.loads(container_input.get())
                else:
                    data = container_input

                results = jmespath.search(inner_expr, data)
                if results is None:
                    results = []
                elif not isinstance(results, list):
                    results = [results]

            except Exception as e:
                generic_logger.error(f"[JSON EXPR ERROR] {expr_str} | {e}")
                results = []

        else:
            raise ValueError(f"Unsupported selector type: {selector_type}")

        
        if transform_part:
            transform_chain = re.findall(r'\.(\w+)\((.*?)\)', transform_part)
            transformed = []

            for val in results if isinstance(results, list) else [results]:
                base_value = str(val)
                for func_name, args_str in transform_chain:
                    func = TRANSFORM_FUNCTIONS.get(func_name)
                    if not func:
                        generic_logger.warning(f"[TRANSFORM] Unsupported function: {func_name}")
                        continue
                    try:
                        args = eval(f"[{args_str}]") if args_str else []
                        generic_logger.info(f"[TRANSFORM APPLY] {func_name}({args}) on {base_value!r}")
                        base_value = func(base_value, *args)
                    except Exception as e:
                        generic_logger.warning(f"[TRANSFORM ERROR] {func_name}({args_str}) failed on {base_value!r}: {e}")
                transformed.append(base_value)

            return Wrapper(transformed)

        
        return Wrapper(results)

    if isinstance(expr, list):
        result = container
        for i, sub_expr in enumerate(expr):
            generic_logger.info(f"[CHAIN DEBUG] Step {i + 1}: {sub_expr}")
            result = evaluate_expression(sub_expr, result)
        return result if isinstance(result, Wrapper) else Wrapper(result)

    return evaluate_expression(expr, container)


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