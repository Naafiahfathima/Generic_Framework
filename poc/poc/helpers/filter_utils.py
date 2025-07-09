"""Utilities for applying anchor href-based filters in Scrapy spiders, supporting both fallback and section-based filtering, with cache support."""
import scrapy
from typing import Any, Dict, Generator
from poc.logging_config import generic_logger
from poc.utils import convert_absolute_url, parse_selector_expression
from poc.helpers.cache_utils import is_cached, load_cached_html


def apply_anchor_href_filters(
    response: scrapy.http.Response,
    spider: Any,
    filter_config: Dict[str, Any],
    default_headers: Dict[str, str]
) -> Generator[scrapy.Request, None, None]:
    """
    Applies anchor href-based filters to a Scrapy response, yielding filtered requests.

    Args:
        response (scrapy.http.Response): The response object to filter.
        spider (Any): The spider instance (should have cache_data and config_file_basename attributes).
        filter_config (Dict[str, Any]): The filter configuration dictionary.
        default_headers (Dict[str, str]): Headers to use for filtered requests.

    Yields:
        scrapy.Request: Filtered requests for each matching filter value.
    """
    container_path = filter_config.get("container_path")
    attributes = filter_config.get("attributes", {})
    value_path = attributes.get("filter_values_path")
    link_path = attributes.get("filter_values_link")
    group_path = attributes.get("filter_group_path")
    filter_sections = filter_config.get("filter_section")
    fallback_mode = False

    if not container_path or not value_path or not link_path:
        generic_logger.warning(
            "Missing required filter config: container_path, value_path or link_path.")
        return

    if not filter_sections:
        fallback_mode = True
        generic_logger.warning(
            "No filter_section defined — fallback mode enabled: applying all filters grouped by filter_group_path.")

    containers = parse_selector_expression(container_path, response)
    generic_logger.info("Found %d filter containers", len(containers))

    for container in containers:
        try:
            label = parse_selector_expression(
                value_path, container).get(default="").strip()
            link = parse_selector_expression(
                link_path, container).get(default="").strip()
            group = parse_selector_expression(group_path, container).get(
                default="").strip().lower() if group_path else "filters"
            generic_logger.info(
                "FILTER: Extracted label='%s', link='%s', group='%s'", label, link, group)
        except Exception as e:
            generic_logger.warning(
                "Error extracting filter item: %s", e, exc_info=True)
            continue

        check_val = label.lower()
        matched_section = None

        if fallback_mode:
            # No filter_section — apply everything grouped by extracted group
            if link:
                filtered_url = convert_absolute_url(link, response)
                generic_logger.info(
                    "Following filtered URL for %s: %s", group, filtered_url)

                meta = response.meta.copy()
                meta.update({
                    "filtered_applied": True,
                    "filter_label": label,
                    "filter_field": group
                })

                if spider.cache_data and is_cached(spider.config_file_basename, filtered_url):
                    spider.logger.info(
                        "[CACHE] Loading cached HTML for filtered URL: %s", filtered_url
                    )
                    cached_html = load_cached_html(
                        spider.config_file_basename, filtered_url)
                    yield scrapy.Request(
                        url=filtered_url,
                        headers=default_headers,
                        meta={**meta, "cached_html": cached_html},
                        callback=spider.parse,
                        dont_filter=True
                    )
                else:
                    yield scrapy.Request(
                        url=filtered_url,
                        headers=default_headers,
                        meta=meta,
                        callback=response.request.callback,
                        dont_filter=True
                    )
                continue

        # Normal mode with filter_section matching
        for section in filter_sections:
            section_name = section.get("filter_name", "").lower()
            if group != section_name:
                generic_logger.debug(
                    "SKIP: Group '%s' != section_name '%s'", group, section_name)
                continue

            includes = [val.lower()
                        for val in section.get("filter_values", [])]
            generic_logger.debug(
                "CHECKING: '%s' in %s (for group '%s')", check_val, includes, group)
            if includes and check_val not in includes:
                generic_logger.debug(
                    "SKIP: Label '%s' not in includes list", check_val)
                continue

            matched_section = section
            break

        if matched_section:
            filter_name = matched_section.get("filter_name", "unknown")
            if link:
                filtered_url = convert_absolute_url(link, response)
                generic_logger.info(
                    "Following filtered URL for %s: %s", filter_name, filtered_url)

                meta = response.meta.copy()
                meta.update({
                    "filtered_applied": True,
                    "filter_label": label,
                    "filter_field": filter_name
                })

                if spider.cache_data and is_cached(spider.config_file_basename, filtered_url):
                    spider.logger.info(
                        "[CACHE] Loading cached HTML for filtered URL: %s", filtered_url
                    )
                    cached_html = load_cached_html(
                        spider.config_file_basename, filtered_url)
                    yield scrapy.Request(
                        url=filtered_url,
                        headers=default_headers,
                        meta={**meta, "cached_html": cached_html},
                        callback=spider.parse,
                        dont_filter=True
                    )
                else:
                    yield scrapy.Request(
                        url=filtered_url,
                        headers=default_headers,
                        meta=meta,
                        callback=response.request.callback,
                        dont_filter=True
                    )
