import os
import hashlib
from dotenv import load_dotenv


load_dotenv(dotenv_path=os.path.join(os.getcwd(), ".env"))
CACHE_DIR = os.getenv("CACHE_DIR", "cache")
print(f"Using cache directory: {CACHE_DIR}")


def get_url_hash(url):
    return hashlib.md5(url.encode()).hexdigest()


def get_cache_path(config_name, url):
    hashed = get_url_hash(url)
    return os.path.join(CACHE_DIR, config_name, f"{hashed}.html")


def is_cached(config_name, url):
    return os.path.exists(get_cache_path(config_name, url))


def save_html_to_cache(config_name, url, html):
    path = get_cache_path(config_name, url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def load_cached_html(config_name, url):
    path = get_cache_path(config_name, url)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
