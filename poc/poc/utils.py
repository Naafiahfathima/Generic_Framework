import json
import yaml
import validators


def get_headers_for_level(level_config, default_headers):
    return level_config.get("headers") or default_headers or {}


def load_config(path=None):
    """Load the YAML configuration file."""
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def convert_absolute_url(url, response):
    """
    Ensure the given URL is absolute. 
    If it's relative, convert it using response.urljoin().
    """
    if url and not url.startswith("http"):
        return response.urljoin(url)
    return url


def is_url_field(value):
    value = str(value)
    return validators.url(value) or ("/" in value and " " not in value)


def merge_dicts(d1, d2):
    """Merge d2 into d1 recursively."""
    for k, v in d2.items():
        if k in d1 and isinstance(d1[k], dict) and isinstance(v, dict):
            merge_dicts(d1[k], v)
        else:
            d1[k] = v
    return d1


def extract_and_filter_records(redis_client, redis_hash_key, fields_to_include=None, logger=None):
    """
    Extract all items from Redis and filter them to include only specific fields if provided.
    If no fields are provided, all fields will be included.
    """
    raw_records = redis_client.hgetall(redis_hash_key)
    apply_filter = bool(fields_to_include)
    filtered_records = []

    for redis_field_key, redis_value in raw_records.items():
        try:
            record = json.loads(redis_value)

            if apply_filter:
                record = {key: value for key,
                          value in record.items() if key in fields_to_include}

            filtered_records.append(record)
        except Exception as e:
            if logger:
                logger.error(
                    f"Error parsing Redis field {redis_field_key}: {e}")

    return filtered_records
