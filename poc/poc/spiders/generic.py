"""
generic.py
-----------
This module defines the GenericSpider class for Scrapy, which is a configurable spider
capable of multi-level navigation, filtering, pagination, and extraction based on YAML configs.
It supports caching.
"""

import json
import os
import time
from typing import Any, Dict, Generator, Optional
from urllib.parse import urlencode

import scrapy
from dotenv import find_dotenv, load_dotenv
from poc.helpers.cache_utils import (is_cached, load_cached_html,save_html_to_cache)
from poc.helpers.config_validator import validate_config
from poc.helpers.extraction_utils import extract_items_from_final_level
from poc.helpers.filter_utils import apply_anchor_href_filters, apply_query_param_filters
from poc.helpers.navigation_utils import handle_navigation_blocks
from poc.helpers.pagination_utils import handle_pagination
from poc.helpers.selenium_utils import get_parsed_selector
from poc.logging_config import generic_logger, setup_logging
from poc.utils import get_headers_for_level, load_config, merge_dicts
from pydantic import ValidationError
from scrapy.http import HtmlResponse


class GenericSpider(scrapy.Spider):
    """
    A generic, highly-configurable Scrapy spider supporting multi-level navigation,
    filtering, pagination, and extraction, driven by YAML configuration files.
    """
    name = "generic"

    def __init__(self, config_path: Optional[str] = None, config_file: Optional[str] = None, *args: Any, **kwargs: Any) -> None:
        """
        Initializes the GenericSpider.

        Args:
            config_path (Optional[str]): Absolute path to the YAML config file.
            config_file (Optional[str]): Config file name (looked up in CONFIG_BASE_PATH).
            *args: Additional positional arguments for Scrapy Spider.
            **kwargs: Additional keyword arguments. Supports 'cache_data' (str/bool).

        Raises:
            ValueError: If config path is not provided or environment variable is missing.
            ValidationError: If config validation fails.
        """
        super().__init__(*args, **kwargs)
        load_dotenv(find_dotenv())
        setup_logging()
        self.cache_data: bool = kwargs.get("cache_data", "true").lower() != "false"

        base_config_path = os.getenv("CONFIG_BASE_PATH")
        if not base_config_path:
            generic_logger.error("CONFIG_BASE_PATH environment variable not set.")
            raise ValueError("CONFIG_BASE_PATH env var not set.")

        if config_path:
            full_config_path = config_path
            self.config_file_basename = os.path.splitext(os.path.basename(config_path))[0]
        elif config_file:
            full_config_path = os.path.join(base_config_path, config_file)
            self.config_file_basename = os.path.splitext(os.path.basename(config_file))[0]
        else:
            generic_logger.error("Neither 'config_path' nor 'config_file' provided.")
            raise ValueError("Either 'config_path' or 'config_file' must be provided.")

        # try:
        #     validate_config(full_config_path)
        # except ValidationError as e:
        #     generic_logger.error("Config validation failed: %s", e)
        #     raise

        try:
            scraping_config = load_config(full_config_path)
            meta_config_path = full_config_path.replace(".yaml", "_meta.yaml")
            if os.path.exists(meta_config_path):
                meta_config = load_config(meta_config_path)
                self.config = merge_dicts(scraping_config, meta_config)
                generic_logger.info(
                    "Merged base and meta configs from %s", meta_config_path)
            else:
                self.config = scraping_config
                generic_logger.info(
                    "Loaded base config only from %s", full_config_path)
        except Exception as e:
            generic_logger.error(
                "Failed to load configuration: %s", e, exc_info=True)
            self.config = {}

        self.start_urls = self.config.get('start_urls', [])
        self.default_headers = self.config.get('default_headers', {})
        generic_logger.info(
            "Spider initialized with config file: %s", full_config_path)


    def start_requests(self) -> Generator[scrapy.Request, None, None]:
        """
        Start the spider by sending requests to all start URLs defined in the config.
        Attaches initial metadata such as level=0 and optionally cached HTML.

        Yields:
            scrapy.Request: The initial requests to be scheduled by Scrapy.
        """
        if not self.start_urls:
            generic_logger.warning("No start URLs defined in configuration.")
        params = self.config.get("params", {}) or {}
        headers = get_headers_for_level(self.config.get("level_0", {}), self.default_headers)

        
        for url in self.start_urls:
            full_url = f"{url}?{urlencode(params, doseq=True)}" if params else url
            meta = {"level": 0}
            if params:
                meta["params"] = params
            if self.cache_data and is_cached(self.config_file_basename, url):
                generic_logger.info("Loading cached HTML for: %s", url)
                meta["cached_html"] = load_cached_html(self.config_file_basename, full_url)

                yield scrapy.Request(
                    url=full_url,
                    headers=headers,
                    meta=meta,
                    callback=self.parse,
                    dont_filter=True
                )
            else:
                generic_logger.debug("Requesting fresh URL: %s", full_url)
                yield scrapy.Request(
                    url=full_url,
                    headers=headers,
                    meta=meta,
                    callback=self.parse
                )

    def _is_final_level(self, current_level: int) -> bool:
        """
        Determines whether the current level is the final level by checking if the next level config exists.

        Args:
            current_level (int): The current navigation level.

        Returns:
            bool: True if this is the final level, False otherwise.
        """
        next_level = self.config.get(f"level_{current_level + 1}")
        is_final = not bool(next_level)
        generic_logger.debug("Level %s is final: %s", current_level, is_final)
        return is_final

    def parse(self, response: scrapy.http.Response) -> Optional[Generator[Any, None, None]]:
        """
        Main parsing function.
        Handles navigation, filter application, pagination, and final item extraction
        based on the current config level and page content.

        Args:
            response (scrapy.http.Response): The response object to parse.

        Yields:
            Any: Requests to be scheduled by Scrapy.
        """
        start_time = time.time()
        try:
            if "cached_html" in response.meta:
                body = response.meta.pop("cached_html")
                response = HtmlResponse(
                    url=response.url,
                    body=body,
                    encoding="utf-8",
                    request=response.request
                )
            is_valid_html_response = (
                response.status == 200
                and "text/html" in response.headers.get("Content-Type", b"").decode()
                and response.text.strip()
            )

            should_write_to_cache = (
                not self.cache_data or not is_cached(
                    self.config_file_basename, response.url)
            )

            if is_valid_html_response and should_write_to_cache:
                generic_logger.info("Saving HTML to cache for: %s", response.url)
                save_html_to_cache(self.config_file_basename, response.url, response.text)
            t1 = time.time()
            generic_logger.info("Time to load cache: %.3fs", t1 - start_time)
            current_level = response.meta.get("level", 0)
            level_config = self.config.get(f"level_{current_level}")
            response.meta.setdefault("start_url", response.url)
            parent_data = response.meta.get("parent_item", {})
            generic_logger.info("Parsing level %s for URL: %s", current_level, response.url)

            # if response is JSON, load it into a dict here ──
            content_type = response.headers.get("Content-Type", b"").decode().lower()
            if "application/json" in content_type:
                try:
                    parsed_html = json.loads(response.text)
                    generic_logger.info("[JSON RESPONSE] top‐level keys: %s", list(parsed_html.keys()))
                except Exception as e:
                    generic_logger.error("[JSON PARSE ERROR] %s", e)
                    parsed_html = {}
            else:
                # ── fall back to your existing HTML/script logic ──
                if level_config.get("script_container"):
                    parsed_html = response 
                else:
                    parsed_html = get_parsed_selector(response, level_config)
            t2 = time.time()
            generic_logger.info("Time to parse HTML: %.3fs", t2 - t1)

            # Handle navigation to next level
            nav_start = time.time()
            if level_config and "block" in level_config:
                generic_logger.debug("Handling navigation block at level %s", current_level)
                yield from handle_navigation_blocks(
                    response, self, parsed_html, level_config, parent_data, current_level, self.config, get_headers_for_level(
                        level_config, self.default_headers)
                )
            nav_end = time.time()
            generic_logger.info("Time for navigation: %.3fs", nav_end - nav_start)

            is_final_level = self._is_final_level(current_level)
            filtered_applied = response.meta.get("filtered_applied", False)

            # PAGINATION FIRST (for unfiltered or filtered pages)
            if is_final_level:
                is_filtered = response.meta.get("filtered_applied", False)
                filters_config = self.config.get("filters", {})
                filters_allow_pagination = filters_config.get("pagination", False) == True

                if is_filtered:
                    if filters_allow_pagination:
                        generic_logger.debug("Filtered page: pagination enabled in config.")
                        yield from handle_pagination(
                            response, self, level_config, current_level, get_headers_for_level(level_config, self.default_headers), self.parse
                        )
                    else:
                        generic_logger.debug("Filtered page: pagination disabled in config.")
                else:
                    if "pagination" in level_config:
                        generic_logger.debug("Unfiltered page: applying pagination.")
                        yield from handle_pagination(
                            response, self, level_config, current_level, get_headers_for_level(level_config, self.default_headers), self.parse
                        )

            # FINAL EXTRACTION: Always extract data (filtered or unfiltered)
            if is_final_level:
                # Collect explicitly included fields from config
                config_keys = []
                for level in range(current_level):
                    level_block = self.config.get(f"level_{level}", {}).get("block", {})
                    config_keys.extend(level_block.get("include_fields_in_final_output", []))

                # Auto-include all menu_* fields from parent_data (e.g., menu_1, menu_2_link, etc.)
                dynamic_keys = [key for key in parent_data if key.startswith("menu_")]

                # Merge and deduplicate
                include_keys = list(dict.fromkeys(config_keys + dynamic_keys))

                generic_logger.debug("Include keys for final level injection: %s", include_keys)
                generic_logger.debug("Passing parent_data to listings: %s", parent_data)
                ext_start = time.time()
                yield from extract_items_from_final_level(
                    response, parsed_html, self.config, parent_data, include_keys
                )
                ext_end = time.time()
                generic_logger.info("Time for extraction: %.3fs", ext_end - ext_start)

            # FILTER APPLICATION: Only apply if NOT already applied
            is_paginated = response.meta.get("pagination_applied", False)

            # apply filters ONLY once, not from paginated pages
            if is_final_level and not filtered_applied and not is_paginated:
                apply_filters = self.config.get("listings", {}).get("apply_filters", False) == True
                if apply_filters:
                    generic_logger.debug("Final level reached. Filters are enabled. Applying filters now.")
                    filter_config = self.config.get("filters", {})
                    if filter_config.get("anchor_href", False) == True:
                        yield from apply_anchor_href_filters(response, self, filter_config, get_headers_for_level(level_config, self.default_headers))

                    elif filter_config.get("query_param", False) == True:
                        yield from apply_query_param_filters(response, self, filter_config, get_headers_for_level(level_config, self.default_headers))
                    else:
                        generic_logger.warning("No recognized filter type enabled in config.")
                else:
                    generic_logger.info("Final level reached. Filters disabled.")
        except Exception as e:
            generic_logger.error("Exception occurred during parsing level %s: %s", response.meta.get("level", '?'), str(e), exc_info=True)
        end_time = time.time()
        generic_logger.info("Total parse time for %s: %.3fs", response.url, end_time - start_time)
