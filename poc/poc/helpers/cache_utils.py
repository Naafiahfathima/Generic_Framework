"""Utility functions for caching HTML responses to disk, including cache path management, saving, loading, and cache existence checks."""
import os
import hashlib
from typing import Optional
from dotenv import load_dotenv
from poc.logging_config import generic_logger


load_dotenv(dotenv_path=os.path.join(os.getcwd(), ".env"))
CACHE_DIR = os.getenv("CACHE_DIR", "cache")
generic_logger.info("Using cache directory: %s", CACHE_DIR)


def get_url_hash(url: str) -> str:
    """
    Generate an MD5 hash for a given URL string.

    Args:
        url (str): The URL to hash.

    Returns:
        str: The MD5 hash of the URL.
    """
    return hashlib.md5(url.encode()).hexdigest()


def get_cache_path(config_name: str, url: str) -> str:
    """
    Construct the cache file path for a given config and URL.

    Args:
        config_name (str): The configuration or spider name.
        url (str): The URL to cache.

    Returns:
        str: The full path to the cache file.
    """
    hashed_value = get_url_hash(url)
    return os.path.join(CACHE_DIR, config_name, f"{hashed_value}.html")


def is_cached(config_name: str, url: str) -> bool:
    """
    Check if a cached HTML file exists for the given config and URL.

    Args:
        config_name (str): The configuration or spider name.
        url (str): The URL to check.

    Returns:
        bool: True if the cache file exists, False otherwise.
    """
    path = get_cache_path(config_name, url)
    exists = os.path.exists(path)
    generic_logger.debug(
        "[CACHE] Checking cache for URL: %s | Hash: %s | Exists: %s", url, get_url_hash(url), exists)
    return os.path.exists(get_cache_path(config_name, url))


def save_html_to_cache(config_name: str, url: str, html: str) -> None:
    """
    Save HTML content to the cache for a given config and URL.

    Args:
        config_name (str): The configuration or spider name.
        url (str): The URL being cached.
        html (str): The HTML content to save.

    Returns:
        None
    """
    path = get_cache_path(config_name, url)
    hashed_value = get_url_hash(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
        generic_logger.info(
            "[CACHE] Saved HTML for %s | Hash: %s", url, hashed_value)


def load_cached_html(config_name: str, url: str) -> Optional[str]:
    """
    Load cached HTML content for a given config and URL.

    Args:
        config_name (str): The configuration or spider name.
        url (str): The URL whose cache to load.

    Returns:
        Optional[str]: The cached HTML content, or None if not found.
    """
    path = get_cache_path(config_name, url)
    hashed_value = get_url_hash(url)
    generic_logger.info(
        "[CACHE] Loaded cached HTML for %s | Hash: %s", url, hashed_value)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
