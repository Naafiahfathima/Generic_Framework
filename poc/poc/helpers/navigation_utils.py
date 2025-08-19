import html
import json
import re
from urllib.parse import urlencode
import scrapy
from typing import Any, Dict, Generator, Optional

from poc.helpers.cache_utils import is_cached, load_cached_html
from poc.logging_config import generic_logger
from poc.utils import (
    build_from_url_template,
    convert_absolute_url,
    is_selector,
    is_url_field,
    parse_selector_expression
)

def _parse_script_json(script_expr, response):
    try:
        sel = parse_selector_expression(script_expr, response)  # may be SelectorList/Selector/str

        # 1) Normalize to string
        if hasattr(sel, "getall"):               # SelectorList
            # getall() gives list[str]; if it’s a list of nodes, take their text() first
            texts = sel.getall()
            if texts and not isinstance(texts[0], str):
                # defensive: extract text from each node
                texts = [s.get() if hasattr(s, "get") else str(s) for s in sel]
            raw = "".join(texts)
        elif hasattr(sel, "get"):                # Selector
            # Prefer text() if the node slipped in without ::text
            txt = sel.xpath("text()").getall()
            raw = "".join(txt) if txt else sel.get(default="")
        else:
            raw = sel if isinstance(sel, str) else str(sel)

        # Sometimes Next.js JSON is HTML-escaped; unescape then strip
        raw = html.unescape(raw).strip()
        if not raw:
            generic_logger.error("[SCRIPT_CONTAINER ERROR] Empty content for %r", script_expr)
            return None

        return json.loads(raw)
    except Exception as e:
        generic_logger.error("[SCRIPT_CONTAINER ERROR] %s", e)
        return None

def _extract_nav_item(container: Any, parsed_html: Any, block_config: Dict[str, Any],
                      current_level: int, response: scrapy.http.Response) -> Dict[str, Any]:
    level_suffix = str(current_level + 1)
    nav_item: Dict[str, Any] = {}

    for attr, expr in block_config.get("attributes", {}).items():
        try:
            raw_val = parse_selector_expression(expr, container).get(default="")

            # if isinstance(raw_val, (dict, list)):
            if not raw_val:
                raw_val = parse_selector_expression(expr, parsed_html).get(default="")

            if not isinstance(raw_val, str):
                raw_val = str(raw_val)
            value = raw_val.strip()

            if is_url_field(value):
                value = convert_absolute_url(value, response)

            if attr == "menu":
                nav_item[f"menu_{level_suffix}"] = value
            elif attr == "menu_link":
                nav_item[f"menu_{level_suffix}_link"] = value
            else:
                nav_item[attr] = value

        except Exception as e:
            generic_logger.error("Error extracting %s at level %d: %s", attr, current_level, e)

    return nav_item

def _build_next_level_url(base_url: str, nav_item: Dict[str, Any], block_config: Dict[str, Any]) -> str:
    params_cfg = block_config.get("next_level_params", {})
    resolved = {}

    for key, value in params_cfg.items():
        # Special case: payload should always be serialized as a JSON string
        if key == "payload" and isinstance(value, dict):
            try:
                payload_str = json.dumps(value)
                for placeholder, val in nav_item.items():
                    payload_str = payload_str.replace(f"{{{placeholder}}}", str(val))
                resolved[key] = payload_str
            except Exception as e:
                generic_logger.error("Error serializing payload: %s", e, exc_info=True)
                resolved[key] = ""
        else:
            # Replace using nav_item if key is a reference, otherwise pass literal
            resolved[key] = nav_item.get(value, value)

    return f"{base_url}?{urlencode(resolved, doseq=True)}"

def _resolve_next_url(container: Any, next_url_expr: str, nav_item: Dict[str, Any],
                      response: scrapy.http.Response, block_config: Dict[str, Any]) -> Optional[str]:
    """
    Resolves the next URL for navigation.
    Supports:
      - Direct URL + next_level_params (recommended)
      - Selector-based URL extraction
      - URL template strings
    """
    if next_url_expr.startswith("http://") or next_url_expr.startswith("https://"):
        return _build_next_level_url(next_url_expr, nav_item, block_config)

    elif is_selector(next_url_expr):
        fragment = parse_selector_expression(next_url_expr, container).get(default="")
        fragment = fragment.strip() if isinstance(fragment, str) else str(fragment).strip()
        return convert_absolute_url(fragment, response) if fragment else None

    else:
        return build_from_url_template(container, next_url_expr, response.url)


def handle_navigation_blocks(
    response: scrapy.http.Response,
    spider: Any,
    parsed_html: Any,
    level_config: Dict[str, Any],
    parent_data: Dict[str, Any],
    current_level: int,
    config: Dict[str, Any],
    headers: Dict[str, str]
) -> Generator[scrapy.Request, None, None]:

    block_config = level_config.get("block", {})
    script_expr = level_config.get("script_container")

    if script_expr:
        parsed_from_script = _parse_script_json(script_expr, response)
        if parsed_from_script:
            parsed_html = parsed_from_script
        else:
            return  

    container_expr = block_config.get("container", "")
    containers = parse_selector_expression(container_expr, parsed_html)
    generic_logger.info("Found %d containers in navigation block at level %d", len(containers), current_level)

    level_suffix = str(current_level + 1)
    include_list = [v.lower() for v in block_config.get("include", [])]
    attribute_to_match = block_config.get("attribute_to_match")
    next_level_config = config.get(f"level_{current_level + 1}")
    next_url_expr = block_config.get("next_level_url", "").strip()

    for idx, container in enumerate(containers):
        nav_item = _extract_nav_item(container, parsed_html, block_config, current_level, response)

        if attribute_to_match and include_list:
            check_key = (
                f"menu_{level_suffix}" if attribute_to_match == "menu"
                else f"menu_{level_suffix}_link" if attribute_to_match == "menu_link"
                else attribute_to_match
            )
            if nav_item.get(check_key, "").lower() not in include_list:
                generic_logger.info(
                    "Skipping container %d: %s=%r not in include %s",
                    idx, check_key, nav_item.get(check_key), include_list
                )
                continue

        if not next_url_expr or not next_level_config:
            generic_logger.info("Container %d: no next_level_url or missing level_%d config", idx, current_level+1)
            continue

        next_url = _resolve_next_url(container, next_url_expr, nav_item, response, block_config)
        if not next_url:
            generic_logger.info("Container %d produced no URL; skipping", idx)
            continue

        req_meta = {
            "level": current_level + 1,
            "parent_item": {**parent_data, **nav_item}
        }

        if spider.cache_data and is_cached(spider.config_file_basename, next_url):
            generic_logger.info("[CACHE] nav for %r", next_url)
            req_meta["cached_html"] = load_cached_html(spider.config_file_basename, next_url)

        generic_logger.info("Yielding request for container %d → %s", idx, next_url)
        yield scrapy.Request(
            url=next_url,
            headers=headers,
            meta=req_meta,
            callback=response.request.callback,
            dont_filter=True,
        )
