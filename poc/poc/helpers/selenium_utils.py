"""Selenium utility functions for Scrapy spiders, including WebDriver management and JS-based page rendering."""
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time
import scrapy
from typing import Any, Dict, Optional
from poc.logging_config import generic_logger

_driver = None


def get_driver() -> webdriver.Chrome:
    """
    Get or initialize a singleton Selenium Chrome WebDriver instance.

    Returns:
        webdriver.Chrome: The Selenium Chrome WebDriver instance.

    Raises:
        Exception: If the WebDriver cannot be initialized.
    """
    global _driver
    if _driver is None:
        try:
            options = webdriver.ChromeOptions()
            options.add_argument("--headless")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            service = Service(ChromeDriverManager().install())
            _driver = webdriver.Chrome(service=service, options=options)
            _driver.set_page_load_timeout(30)
            generic_logger.info("Initialized new Selenium WebDriver")
        except Exception as e:
            generic_logger.error(
                "Failed to initialize WebDriver: %s", e, exc_info=True)
            raise
    return _driver


def render_page_with_selenium(url: str, delay: int = 3) -> scrapy.Selector:
    """
    Render a page using Selenium and return a Scrapy Selector for the rendered HTML.

    Args:
        url (str): The URL to render.
        delay (int): Seconds to wait after loading the page (default: 3).

    Returns:
        scrapy.Selector: Selector for the rendered page source.
    """
    try:
        generic_logger.info("Rendering with Selenium: %s", url)
        driver = get_driver()
        driver.get(url)
        time.sleep(delay)
        return scrapy.Selector(text=driver.page_source)
    except Exception as e:
        generic_logger.error(
            "Selenium rendering failed for %s: %s", url, e, exc_info=True)
        return scrapy.Selector(text="")


def get_parsed_selector(response: scrapy.http.Response, level_config: Optional[Dict[str, Any]]) -> Any:
    """
    Returns the parsed HTML selector.
    If the page is JavaScript-based, uses Selenium to render and return the DOM.

    Args:
        response (scrapy.http.Response): The response object.
        level_config (Optional[Dict[str, Any]]): The config for the current level.

    Returns:
        Any: The parsed selector or the original response.
    """
    try:
        if level_config and level_config.get("type", "default").lower() == "js":
            generic_logger.debug(
                "Rendering JS content at: %s", response.url)
            return render_page_with_selenium(response.url)
        generic_logger.info(
            "Returning original HTML response for %s", response.url)
        return response
    except Exception as e:
        generic_logger.error(
            "Error rendering selector for %s: %s", response.url, e, exc_info=True)
        return response


def close_driver():
    """
    Close the Selenium WebDriver instance, if it is running.
    """
    global _driver
    if _driver:
        try:
            generic_logger.info("Closing Selenium WebDriver")
            _driver.quit()
        except Exception as e:
            generic_logger.error(
                "Error while closing WebDriver: %s", e, exc_info=True)
        finally:
            _driver = None
