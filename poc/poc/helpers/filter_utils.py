import scrapy
from poc.logging_config import generic_logger
from poc.utils import convert_absolute_url
from poc.helpers.cache_utils import is_cached, load_cached_html
from scrapy.http import HtmlResponse


def apply_anchor_href_filters(response, spider, filter_config, default_headers):
    container_xpath = filter_config.get("container_xpath")
    attributes = filter_config.get("attributes", {})
    value_xpath = attributes.get("filter_values_xpath")
    link_xpath = attributes.get("filter_values_link")
    group_xpath = attributes.get("filter_group_xpath")
    filter_sections = filter_config.get("filter_section")
    fallback_mode = False

    if not container_xpath or not value_xpath or not link_xpath:
        generic_logger.warning(
            "Missing required filter config: container_xpath, value_xpath or link_xpath.")
        return

    if not filter_sections:
        fallback_mode = True
        generic_logger.warning(
            "No filter_section defined — fallback mode enabled: applying all filters grouped by filter_group_xpath.")

    containers = response.xpath(container_xpath)
    generic_logger.info("Found %d filter containers", len(containers))

    for container in containers:
        try:
            label = container.xpath(value_xpath).get(default="").strip()
            link = container.xpath(link_xpath).get(default="").strip()
            group = container.xpath(group_xpath).get(
                default="").strip().lower() if group_xpath else "filters"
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
                    fake_request = scrapy.Request(
                        url=filtered_url, headers=default_headers, meta=meta)
                    fake_response = HtmlResponse(
                        url=filtered_url, body=cached_html, encoding="utf-8", request=fake_request)
                    yield from spider.parse(fake_response)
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
                continue

            includes = [val.lower()
                        for val in section.get("filter_values", [])]
            if includes and check_val not in includes:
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
                    fake_request = scrapy.Request(
                        url=filtered_url, headers=default_headers, meta=meta)
                    fake_response = HtmlResponse(
                        url=filtered_url, body=cached_html, encoding="utf-8", request=fake_request)
                    yield from spider.parse(fake_response)
                else:
                    yield scrapy.Request(
                        url=filtered_url,
                        headers=default_headers,
                        meta=meta,
                        callback=response.request.callback,
                        dont_filter=True
                    )
