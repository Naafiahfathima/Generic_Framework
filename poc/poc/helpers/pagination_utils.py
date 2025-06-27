import scrapy
from poc.helpers.cache_utils import is_cached, load_cached_html
from poc.logging_config import generic_logger
from poc.utils import convert_absolute_url, parse_selector_expression


def _handle_pagination(response, spider, level_config, current_level, default_headers, parse_callback):
    """
    Handles pagination for a given response and level configuration.
    Follows the next page link if available, using cache if enabled.
    """
    try:
        page_config = level_config.get("pagination", {})
        if page_config.get("enabled", False) != True:
            return

        page_expr = page_config.get("next_page", "")
        next_page = parse_selector_expression(page_expr, response).get()
        if not next_page:
            generic_logger.info(
                "No next page found at level %s", current_level)
            return

        next_page = convert_absolute_url(next_page, response)
        current_pag_count = response.meta.get("pagination_count", 1)
        page_limit = page_config.get("limit_next_page")

        if page_limit is None or current_pag_count < page_limit:
            meta = response.meta.copy()
            meta["pagination_count"] = current_pag_count + 1
            meta["pagination_applied"] = True
            generic_logger.info(
                "Following pagination link at level %s: %s", current_level, next_page)
            if spider.cache_data and is_cached(spider.config_file_basename, next_page):
                spider.logger.debug(
                    "[CACHE] Loading cached HTML for paginated URL: %s", next_page)
                cached_html = load_cached_html(
                    spider.config_file_basename, next_page)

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
        generic_logger.error(
            "Pagination error at level %s: %s", current_level, e, exc_info=True)
