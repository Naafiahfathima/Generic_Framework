import os
import hashlib
from dotenv import load_dotenv
from poc.logging_config import generic_logger


load_dotenv(dotenv_path=os.path.join(os.getcwd(), ".env"))
CACHE_DIR = os.getenv("CACHE_DIR", "cache")
generic_logger.info("Using cache directory: %s", CACHE_DIR)


def get_url_hash(url):
    return hashlib.md5(url.encode()).hexdigest()


def get_cache_path(config_name, url):
    hashed_value = get_url_hash(url)
    return os.path.join(CACHE_DIR, config_name, f"{hashed_value}.html")


def is_cached(config_name, url):
    path = get_cache_path(config_name, url)
    exists = os.path.exists(path)
    generic_logger.debug(
        "[CACHE] Checking cache for URL: %s | Hash: %s | Exists: %s", url, get_url_hash(url), exists)
    return os.path.exists(get_cache_path(config_name, url))


def save_html_to_cache(config_name, url, html):
    path = get_cache_path(config_name, url)
    hashed_value = get_url_hash(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
        generic_logger.info(
            "[CACHE] Saved HTML for %s | Hash: %s", url, hashed_value)


def load_cached_html(config_name, url):
    path = get_cache_path(config_name, url)
    hashed_value = get_url_hash(url)
    generic_logger.info(
        "[CACHE] Loaded cached HTML for %s | Hash: %s", url, hashed_value)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
