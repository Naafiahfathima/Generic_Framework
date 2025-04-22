import os
import re

import scrapy
from dotenv import load_dotenv
from poc.utils import convert_absolute_url, is_url_field, load_config
from poc.logging_config import setup_logging

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time


class GenericSpider(scrapy.Spider):
    name = "generic"

    def __init__(self, config_path=None, config_file=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        load_dotenv()
        setup_logging()
        base_config_path = os.getenv("CONFIG_BASE_PATH")
        if config_path:
            full_config_path = config_path
        elif config_file:
            full_config_path = os.path.join(base_config_path, config_file)
        else:
            self.logger.info("YAML Config path not provided")
            full_config_path = None

        self.config = load_config(full_config_path)
        self.start_urls = self.config.get('start_urls', [])
        self.default_headers = self.config.get('default_headers', {})
        self.logger.info("Spider initialized using config: %s", config_path)

        self.driver = None

        # chrome_options = webdriver.ChromeOptions()
        # chrome_options.add_argument("--headless")
        # service = Service(ChromeDriverManager().install())
        # self.driver = webdriver.Chrome(service=service, options=chrome_options)
        # self.driver.set_page_load_timeout(30)

    def get_driver(self):
        if self.driver is None:
            chrome_options = webdriver.ChromeOptions()
            chrome_options.add_argument("--headless")
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(
                service=service, options=chrome_options)
            self.driver.set_page_load_timeout(30)
        return self.driver

    def render_page_with_selenium(self, url):
        self.logger.info("Rendering page via Selenium: %s", url)
        driver = self.get_driver()
        driver.get(url)
        time.sleep(3)
        rendered_body = driver.page_source
        return scrapy.Selector(text=rendered_body)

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

        level_key = f"level_{current_level}"
        level_config = self.config.get(level_key)
        headers = level_config.get(
            "headers", self.default_headers) if level_config else self.default_headers

        # Decide whether to use Selenium rendering or the raw response
        if level_config and level_config.get("type", "default").lower() == "js":
            self.logger.info(
                "Using Selenium to render level %s", current_level)
            parsed_html = self.render_page_with_selenium(response.url)
        else:
            parsed_html = response  # Use the original response

        # Check if there's a next level configured
        next_level_config = self.config.get(f"level_{current_level + 1}")
        final_level = not next_level_config  # True if no further level is defined

        # Process navigation containers (if any)
        if level_config and "block" in level_config:
            block_config = level_config.get("block", {})
            container_expr = block_config.get("container", "")
            if container_expr:
                extraction_type = block_config.get("type", "xpath").lower()
                containers = parsed_html.xpath(
                    container_expr) if extraction_type == "xpath" else []
                for container in containers:
                    nav_item = {}
                    for attr, expr in block_config.get("attributes", {}).items():
                        try:
                            # Use parent data if this is a template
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
                                "Error extracting %s in %s: %s", attr, level_key, e, exc_info=True)
                    # Follow next level if defined
                    next_level_expr = block_config.get("next_level_url")
                    if next_level_config and next_level_expr:
                        next_url = container.xpath(next_level_expr).get()
                        if next_url:
                            next_url = convert_absolute_url(next_url, response)
                            yield response.follow(
                                next_url,
                                headers=headers,
                                meta={"level": current_level + 1,
                                      "parent_item": {**parent_data, **nav_item}},
                                callback=self.parse,
                            )

        # Always check for pagination in the current level configuration,
        # even on the final level.
        if level_config and "pagination" in level_config:
            pag_config = level_config.get("pagination", {})
            if pag_config.get("enabled", False):
                pag_expr = pag_config.get("next_page", "")
                if pag_expr:
                    next_page = response.xpath(pag_expr).get()
                    if next_page:
                        next_page = convert_absolute_url(next_page, response)

                        # Retrieve the current pagination count (default to 0)
                        current_pag_count = response.meta.get(
                            "pagination_count", 1)
                        pag_limit = pag_config.get(
                            "limit_next_page", None)  # Set in YAML config

                        # Follow pagination only if within the limit
                        if pag_limit is None or current_pag_count < pag_limit:
                            self.logger.info(
                                "Following pagination link at %s: %s", level_key, next_page)
                            new_meta = response.meta.copy()
                            new_meta["pagination_count"] = current_pag_count + 1
                            yield response.follow(
                                next_page,
                                headers=headers,
                                meta=new_meta,
                                callback=self.parse
                            )

        # If this is the final level, do extraction regardless of pagination
        if final_level:
            self.logger.info(
                "Final level reached. Extracting items from: %s", response.url)
            listings_config = self.config.get("listings", {})
            block_config = listings_config.get("block", {})
            container_expr = block_config.get("container", "")
            extraction_type = block_config.get("type", "xpath").lower()

            if container_expr and extraction_type == "xpath":
                containers = parsed_html.xpath(container_expr)
                for container in containers:
                    final_item = {}
                    for attr, expr in listings_config.get("attributes", {}).items():
                        try:
                            template_match = re.fullmatch(
                                r"\{\{(.*?)\}\}", expr)
                            if template_match:
                                key = template_match.group(1).strip()
                                value = parent_data.get(key, "")
                            else:
                                value = container.xpath(
                                    expr).get(default="").strip()
                                # Check if this field is likely to be a URL; if so, convert it
                                if value and is_url_field(attr, value):
                                    value = convert_absolute_url(
                                        value, response)
                            final_item[attr] = value
                        except Exception as e:
                            self.logger.error(
                                "Error extracting final attribute %s: %s", attr, e, exc_info=True)
                    yield final_item

    def closed(self, reason):
        self.logger.info("Closing Selenium WebDriver: %s", reason)
        if self.driver:
            self.driver.quit()
