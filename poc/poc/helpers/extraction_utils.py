import json
import re
import scrapy
from typing import Any, Dict, Generator, List
from poc.utils import convert_absolute_url, is_url_field, parse_selector_expression
from poc.logging_config import generic_logger


def _resolve_expression(expr: Any, container: Any, item: Dict[str, Any],
                        response: scrapy.http.Response) -> str:
    try:
        # Handle new-style list chaining
        if isinstance(expr, list):
            raw = parse_selector_expression(expr, container).get(default=None)
        else:
            expr = expr.strip()

            # Handle ABS(...) wrapper
            is_absolute = False
            if expr.startswith("ABS(") and expr.endswith(")"):
                is_absolute = True
                expr = expr[4:-1].strip()

            # Case 1: JSON selector
            if expr.lower().startswith("json("):
                raw = parse_selector_expression(expr, container).get(default=None)

            # Case 2: Concatenated expression (e.g., 'base' + 'slug')
            elif "+" in expr:
                parts = [p.strip() for p in re.split(r"\s*\+\s*", expr)]
                pieces: List[str] = []

                for part in parts:
                    if (part.startswith("'") and part.endswith("'")) or (part.startswith('"') and part.endswith('"')):
                        pieces.append(part[1:-1])  # literal string
                    elif part == "start_url":
                        pieces.append(response.meta.get("start_url", ""))
                    else:
                        pieces.append(item.get(part, ""))  # previously extracted field

                raw = "".join(pieces)

            # Case 3: Regular single selector
            else:
                raw = parse_selector_expression(expr, container).get(default=None)

            # Convert dict/list to string
            if isinstance(raw, (dict, list)):
                raw = str(raw)

            val = str(raw or "").strip()

            if is_absolute and is_url_field(val):
                val = convert_absolute_url(val, response)

            return val

        # Final cleanup for list-based processing
        if isinstance(raw, (dict, list)):
            raw = str(raw)

        return str(raw or "").strip()

    except Exception as e:
        generic_logger.error("Error resolving expression %r: %s", expr, e, exc_info=True)
        return ""


def _extract_item_from_container(container: Any, listings: Dict[str, Any],
                                 response: scrapy.http.Response,
                                 parent_data: Dict[str, Any],
                                 include_keys: List[str]) -> Dict[str, Any]:
    item: Dict[str, Any] = {}

    # Step 1: Extract attributes
    for attr, expr in listings.get("attributes", {}).items():
        val = _resolve_expression(expr, container, item, response)
        item[attr] = val

    # Step 2: Inject parent data fields
    for key in include_keys:
        if key in parent_data:
            item[key] = parent_data[key]
            generic_logger.debug("Injected parent field %s = %s", key, parent_data[key])

    # Step 3: Inject applied filter metadata
    if "filter_label" in response.meta and "filter_field" in response.meta:
        k = response.meta["filter_field"].lower().replace(" ", "_")
        item[k] = response.meta["filter_label"]

    item.update(response.meta.get("applied_filters", {}))

    return item


def extract_items_from_final_level(
    response: scrapy.http.Response,
    parsed_html: Any,
    config: Dict[str, Any],
    parent_data: Dict[str, Any],
    include_keys: List[str] = []
) -> Generator[Dict[str, Any], None, None]:

    listings = config.get("listings", {})
    block = listings.get("block", {})
    container_expr = block.get("container", "")

    if not container_expr:
        generic_logger.warning("No container expression in listings config.")

    # Handle HTML or JSON
    content_type = response.headers.get("Content-Type", b"").decode().lower()
    if "application/json" in content_type:
        data = parsed_html if isinstance(parsed_html, (dict, list)) else json.loads(response.text)
    else:
        data = parsed_html

    # Find containers
    containers = parse_selector_expression(container_expr, data)
    generic_logger.info("Found %d containers in final level", len(containers))

    # Extract items
    for container in containers:
        item = _extract_item_from_container(container, listings, response, parent_data, include_keys)
        generic_logger.debug("Extracted item: %r", item)
        yield item
