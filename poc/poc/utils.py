import yaml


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


def is_url_field(field_name, value):
    """
    Determine if a field is likely to be a URL.
    It checks if the field name contains common URL-related keywords,
    or if the value itself appears to be a URL (e.g. contains a slash and no spaces).
    """
    # Define common keywords that indicate a URL field
    keywords = ['link', 'url', 'site', 'website']
    # Check if the field name contains any of the keywords (case-insensitive)
    if any(keyword in field_name.lower() for keyword in keywords):
        return True
    # Optionally, check if the value looks like a URL pattern
    # This is a simple heuristic: if the value has a slash and no spaces, it might be a URL
    if "/" in value and " " not in value:
        return True
    return False
