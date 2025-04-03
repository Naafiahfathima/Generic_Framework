import scrapy
import yaml
import re


def load_config(path='eit.yaml'):
    """Load the YAML configuration file."""
    with open(path, 'r') as f:
        return yaml.safe_load(f)


class GenericSpider(scrapy.Spider):
    name = "generic"

    def __init__(self, config_path=r'C:\Users\naafiah.fathima\Desktop\fw_poc\config\1_prnewswire.yaml', *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config = load_config(config_path)
        self.start_urls = self.config.get('start_urls', [])
        self.default_headers = self.config.get('default_headers', {})
        self.logger.info("Spider initialized using config: %s", config_path)

    def start_requests(self):
        if not self.start_urls:
            self.logger.error("No start_urls found in config!")
        for url in self.start_urls:
            self.logger.info("Starting request for URL: %s", url)
            yield scrapy.Request(url, headers=self.default_headers, meta={"level": 0}, callback=self.parse)

    def parse(self, response):
        current_level = response.meta.get("level", 0)
        parent_data = response.meta.get("parent_item", {})
        self.logger.info("Parsing level %s: %s", current_level, response.url)

        # Get the navigation configuration for the current level.
        level_key = f"level_{current_level}"
        level_config = self.config.get(level_key)

        if level_config:
            headers = level_config.get("headers", self.default_headers)
            block_config = level_config.get("block", {})
            container_expr = block_config.get("container", "")

            if container_expr:
                extraction_type = block_config.get("type", "xpath").lower()
                if extraction_type == "xpath":
                    containers = response.xpath(container_expr)
                else:
                    self.logger.error(
                        "Unsupported extraction type: %s", extraction_type)
                    return

                next_level_config = self.config.get(
                    f"level_{current_level + 1}")
                for container in containers:
                    # Extract attributes inline
                    nav_item = {}
                    extraction_rules = block_config.get("attributes", {})
                    for attr, expr in extraction_rules.items():
                        try:
                            # Check if the expression is a template like "{{menu}}"
                            template_match = re.fullmatch(
                                r"\{\{(.*?)\}\}", expr)
                            if template_match and parent_data:
                                key = template_match.group(1).strip()
                                value = parent_data.get(key, "")
                            else:
                                value = container.xpath(
                                    expr).get(default="").strip()
                            nav_item[attr] = value
                        except Exception as e:
                            self.logger.error(
                                "Error extracting attribute %s in %s: %s", attr, level_key, e, exc_info=True)
                    if parent_data:
                        nav_item = {**parent_data, **nav_item}

                    next_level_expr = block_config.get("next_level_url")
                    if next_level_config and next_level_expr:
                        try:
                            next_url = container.xpath(next_level_expr).get()
                            if next_url:
                                self.logger.info(
                                    "Found next level URL (level %s): %s", current_level + 1, next_url)
                                yield response.follow(
                                    next_url,
                                    headers=headers,
                                    meta={"level": current_level +
                                          1, "parent_item": nav_item},
                                    callback=self.parse
                                )
                            else:
                                self.logger.info(
                                    "No next level URL found using expression: %s", next_level_expr)
                        except Exception as e:
                            self.logger.error(
                                "Error extracting next level URL in %s: %s", level_key, e, exc_info=True)
                    else:
                        self.logger.info(
                            "No further navigation configured for %s; navigation item not yielded.", level_key)

                # Generic pagination handling for the current level
                pag_config = level_config.get("pagination", {})
                if pag_config.get("enabled", False):
                    pag_expr = pag_config.get("next_page", "")
                    if pag_expr:
                        try:
                            next_page = response.xpath(pag_expr).get()
                            if next_page:
                                self.logger.info(
                                    "Found pagination link at %s: %s", level_key, next_page)
                                yield response.follow(next_page, headers=headers, meta=response.meta, callback=self.parse)
                            else:
                                self.logger.info(
                                    "No pagination link found for %s using: %s", level_key, pag_expr)
                        except Exception as e:
                            self.logger.error(
                                "Error extracting pagination link in %s: %s", level_key, e, exc_info=True)
                return
            else:
                self.logger.info(
                    "No container expression provided for %s; switching to final extraction.", level_key)

        # Final extraction using the listings block.
        if "listings" in self.config:
            listings_config = self.config.get("listings")
            headers = self.default_headers
            block_config = listings_config.get("block", {})
            extraction_type = block_config.get("type", "xpath").lower()
            container_expr = block_config.get("container", "")
            if not container_expr:
                self.logger.error("No container expression in listings block.")
                return
            if extraction_type == "xpath":
                containers = response.xpath(container_expr)
            else:
                self.logger.error(
                    "Unsupported extraction type in listings: %s", extraction_type)
                return

            extraction_rules = listings_config.get("attributes", {})
            for container in containers:
                final_item = {}
                for attr, expr in extraction_rules.items():
                    try:
                        # Check if the expression is a template like "{{menu}}"
                        template_match = re.fullmatch(r"\{\{(.*?)\}\}", expr)
                        if template_match:
                            key = template_match.group(1).strip()
                            value = parent_data.get(key, "")
                        else:
                            value = container.xpath(
                                expr).get(default="").strip()
                        final_item[attr] = value
                    except Exception as e:
                        self.logger.error(
                            "Error extracting final attribute %s: %s", attr, e, exc_info=True)
                if parent_data:
                    allowed_keys = listings_config.get("attributes", {}).keys()
                    filtered_parent_data = {
                        k: v for k, v in parent_data.items() if k in allowed_keys}
                    final_item = {**filtered_parent_data, **final_item}
                yield final_item

            # Generic pagination handling for listings section
            pag_config = listings_config.get("pagination", {})
            if pag_config.get("enabled", False):
                pag_expr = pag_config.get("next_page", "")
                if pag_expr:
                    try:
                        next_page = response.xpath(pag_expr).get()
                        if next_page:
                            self.logger.info(
                                "Found pagination link in listings: %s", next_page)
                            yield response.follow(next_page, headers=headers, meta=response.meta, callback=self.parse)
                        else:
                            self.logger.info(
                                "No pagination link found in listings using: %s", pag_expr)
                    except Exception as e:
                        self.logger.error(
                            "Error extracting pagination link in listings: %s", e, exc_info=True)
        else:
            self.logger.error(
                "No navigation or listings configuration found for level %s", current_level)
