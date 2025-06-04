import scrapy
from poc.helpers.cache_utils import is_cached, load_cached_html
from poc.logging_config import generic_logger
from poc.utils import convert_absolute_url, is_url_field
from scrapy.http import HtmlResponse


def handle_navigation_blocks(response, spider, parsed_html, level_config, parent_data, current_level, config, headers):
    block_config = level_config.get("block", {})
    container_expr = block_config.get("container", "")
    extraction_type = block_config.get("type", "xpath").lower()
    containers = parsed_html.xpath(
        container_expr) if extraction_type == "xpath" else []
    attribute_to_match = block_config.get("attribute_to_match")
    include_list = [val.lower() for val in block_config.get("include", [])]
    level_suffix = f"{current_level + 1}"

    generic_logger.info("Found %d containers in navigation block at level %s", len(
        containers), current_level)

    for container in containers:
        nav_item = {}
        for attr, expr in block_config.get("attributes", {}).items():
            try:
                if expr.startswith("{{") and expr.endswith("}}"):
                    key = expr[2:-2].strip()
                    value = parent_data.get(key, "")
                else:
                    value = container.xpath(expr).get(default="").strip()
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
            next_url = container.xpath(next_url_expr).get()
            if next_url:
                next_url = convert_absolute_url(next_url, response)
                generic_logger.debug("Following next level URL: %s", next_url)
                if spider.cache_data and is_cached(spider.config_file_basename, next_url):
                    generic_logger.info(
                        "[CACHE] Loading cached HTML in navigation for: %s", next_url)
                    cached_html = load_cached_html(
                        spider.config_file_basename, next_url)

                    fake_request = scrapy.Request(
                        url=next_url,
                        headers=headers,
                        meta={
                            "level": current_level + 1,
                            "parent_item": {**parent_data, **nav_item}
                        }
                    )

                    fake_response = HtmlResponse(
                        url=next_url,
                        body=cached_html,
                        encoding="utf-8",
                        request=fake_request
                    )

                    yield from spider.parse(fake_response)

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
