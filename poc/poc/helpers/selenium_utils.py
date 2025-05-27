from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time
import scrapy
from poc.logging_config import generic_logger

_driver = None


def get_driver():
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


def render_page_with_selenium(url, delay=3):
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


def close_driver():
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
