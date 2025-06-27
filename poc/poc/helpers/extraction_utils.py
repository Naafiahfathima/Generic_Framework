import re
from poc.utils import convert_absolute_url, is_url_field, parse_selector_expression
from poc.logging_config import generic_logger


def extract_items_from_final_level(response, parsed_html, config, parent_data, include_keys=[]):
    listings_config = config.get("listings", {})
    block_config = listings_config.get("block", {})
    container_expr = block_config.get("container", "")

    if not container_expr:
        generic_logger.warning("No container XPath in listings config.")

    containers = parse_selector_expression(container_expr, parsed_html)
    generic_logger.info("Found %d containers in final level", len(containers))

    for container in containers:
        item = {}
        for attr, expr in listings_config.get("attributes", {}).items():
            try:
                value = parse_selector_expression(
                    expr, container).get(default="").strip()
                if is_url_field(value):
                    value = convert_absolute_url(value, response)
                item[attr] = value
            except Exception as e:
                generic_logger.error(
                    "Error extracting attribute %s: %s", attr, e, exc_info=True)
        for key in include_keys:
            if key in parent_data:
                item[key] = parent_data[key]
                # generic_logger.debug(
                #     "Injected parent field into item: %s = %s", key, parent_data[key])

        if "filter_label" in response.meta and "filter_field" in response.meta:
            key = response.meta["filter_field"].lower().replace(" ", "_")
            item[key] = response.meta["filter_label"]

        item.update(response.meta.get("applied_filters", {}))
        # generic_logger.debug("Extracted item: %s", item)
        yield item
