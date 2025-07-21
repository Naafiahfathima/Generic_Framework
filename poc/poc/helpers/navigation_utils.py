"""Utilities for handling navigation blocks in multi-level Scrapy spiders, supporting parent data injection, attribute matching, and cache support."""
import scrapy
from typing import Any, Dict, Generator
from poc.helpers.cache_utils import is_cached, load_cached_html
from poc.logging_config import generic_logger
from poc.utils import build_from_url_template, convert_absolute_url, is_selector, is_url_field, parse_selector_expression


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
    """
    Handles navigation blocks for a given response and level configuration, yielding requests for the next level.

    Args:
        response (scrapy.http.Response): The current response object.
        spider (Any): The spider instance (should have cache_data and config_file_basename attributes).
        parsed_html (Any): The parsed selector or HTML object.
        level_config (Dict[str, Any]): The configuration for the current level.
        parent_data (Dict[str, Any]): Data from parent navigation levels.
        current_level (int): The current navigation level.
        config (Dict[str, Any]): The full spider configuration.
        headers (Dict[str, str]): Headers to use for the next request.

    Yields:
        scrapy.Request: Requests for the next navigation level.
    """
    block_config = level_config.get("block", {})
    container_expr = block_config.get("container", "")
    containers = parse_selector_expression(container_expr, parsed_html)
    attribute_to_match = block_config.get("attribute_to_match")
    include_list = [val.lower() for val in block_config.get("include", [])]
    level_suffix = f"{current_level + 1}"

    generic_logger.info("Found %d containers in navigation block at level %s", len(
        containers), current_level)

    for container in containers:
        nav_item = {}
        for attr, expr in block_config.get("attributes", {}).items():
            try:
                value = parse_selector_expression(
                    expr, container).get(default="").strip()
                if is_url_field(value):
                    value = convert_absolute_url(value, response)
                if attr == "menu":
                    nav_item[f"menu_{level_suffix}"] = value
                elif attr == "menu_link":
                    nav_item[f"menu_{level_suffix}_link"] = value
                else:
                    nav_item[attr] = value

            except Exception as e:
                generic_logger.error(
                    "Error extracting %s at level %s: %s", attr, current_level, e, exc_info=True)

        if attribute_to_match and include_list:
            attr_to_check = (
                f"menu_{level_suffix}" if attribute_to_match == "menu"
                else f"menu_{level_suffix}_link" if attribute_to_match == "menu_link"
                else attribute_to_match
            )
            check_val = nav_item.get(attr_to_check, "").lower()
            generic_logger.debug(
                "Checking inclusion for %s = '%s'", attr_to_check, check_val)

            if check_val not in include_list:
                generic_logger.debug(
                    "Skipping container as '%s' = '%s' not in include list", attr_to_check, check_val)
                continue

        next_url_expr = block_config.get("next_level_url")
        next_level_config = config.get(f"level_{current_level + 1}")

        if next_url_expr and next_level_config:
            raw_next = block_config.get("next_level_url", "").strip()
            next_url = None

            if is_selector(raw_next):
                # Case A: simple selector → extract & join
                fragment = (
                    parse_selector_expression(raw_next, container)
                    .get(default="")
                    .strip()
                )
                if fragment:
                    next_url = convert_absolute_url(fragment, response)

            else:
                # Case B: URL override + query-template
                # e.g. "https://...html+css(::attr(name))=css(::attr(value))&fsrc=css(::attr(rev))"
                next_url = build_from_url_template(container, raw_next, response.url)

            if next_url:
                generic_logger.debug("Following next level URL: %s", next_url)
                if spider.cache_data and is_cached(spider.config_file_basename, next_url):
                    generic_logger.info(
                        "[CACHE] Loading cached HTML in navigation for: %s", next_url)
                    cached_html = load_cached_html(
                        spider.config_file_basename, next_url)

                    yield scrapy.Request(
                        url=next_url,
                        headers=headers,
                        meta={
                            "level": current_level + 1,
                            "parent_item": {**parent_data, **nav_item},
                            "cached_html": cached_html,
                        },
                        callback=spider.parse,
                        dont_filter=True
                    )

                else:
                    yield scrapy.Request(
                        next_url,
                        headers=headers,
                        meta={
                            "level": current_level + 1,
                            "parent_item": {**parent_data, **nav_item}
                        },
                        callback=response.request.callback
                    )
