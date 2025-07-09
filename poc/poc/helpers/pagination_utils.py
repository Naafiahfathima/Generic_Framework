"""Provides the handle_pagination function for Scrapy spiders, enabling navigation through paginated content using configuration-driven selectors, with support for caching and request deduplication."""

import scrapy
from typing import Any, Callable, Dict, Generator, Optional
from poc.helpers.cache_utils import is_cached, load_cached_html
from poc.logging_config import generic_logger
from poc.utils import convert_absolute_url, parse_selector_expression

def handle_pagination(
    response: scrapy.http.Response,
    spider: Any,
    level_config: Dict[str, Any],
    current_level: int,
    default_headers: Dict[str, str],
    parse_callback: Callable[[scrapy.http.Response], Any]
) -> Optional[Generator[scrapy.Request, None, None]]:
    """
    Handles pagination for a given response and level configuration.
    Follows the next page link if available, using cache if enabled.

    Args:
        response (scrapy.http.Response): The current response object.
        spider (Any): The spider instance (should have cache_data and config_file_basename attributes).
        level_config (Dict[str, Any]): The configuration for the current level.
        current_level (int): The current navigation level.
        default_headers (Dict[str, str]): Headers to use for the next request.
        parse_callback (Callable): The callback function for the next page.

    Yields:
        scrapy.Request: The next page request(s), if pagination is applicable.
    """
    try:
        page_config = level_config.get("pagination", {})
        if page_config.get("enabled", False) != True:
            return

        page_expr = page_config.get("next_page", "")
        next_page = parse_selector_expression(page_expr, response).get()
        if not next_page:
            generic_logger.info("No next page found at level %s", current_level)
            return

        next_page = convert_absolute_url(next_page, response)
        current_pag_count = response.meta.get("pagination_count", 1)
        page_limit = page_config.get("limit_next_page")

        if page_limit is None or current_pag_count < page_limit:
            meta = response.meta.copy()
            meta["pagination_count"] = current_pag_count + 1
            meta["pagination_applied"] = True
            generic_logger.info("Following pagination link at level %s: %s", current_level, next_page)
            if getattr(spider, "cache_data", False) and is_cached(spider.config_file_basename, next_page):
                spider.logger.debug("[CACHE] Loading cached HTML for paginated URL: %s", next_page)
                cached_html = load_cached_html(spider.config_file_basename, next_page)
                yield scrapy.Request(
                    url=next_page,
                    headers=default_headers,
                    meta={**meta, "cached_html": cached_html},
                    callback=parse_callback,
                    dont_filter=True
                )
            else:
                yield response.follow(
                    next_page,
                    headers=default_headers,
                    meta=meta,
                    callback=parse_callback
                )
    except Exception as e:
        generic_logger.error("Pagination error at level %s: %s", current_level, e, exc_info=True)