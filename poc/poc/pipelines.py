import json
import redis


def flatten_records(records):
    if not records:
        return {}

    # Identify all unique keys across records
    all_keys = set()
    for rec in records:
        all_keys.update(rec.keys())

    # Determine common fields
    common = {}
    for key in all_keys:
        values = [rec.get(key) for rec in records if key in rec]
        if len(values) == len(records) and len(set(values)) == 1:
            common[key] = values[0]

    # Initialize the flattened dictionary with common fields
    flattened = dict(common)

    # Process variable fields
    for rec_index, rec in enumerate(records, start=1):
        variable_fields = {k: v for k, v in rec.items() if k not in common}
        if len(variable_fields) == 1:
            for k, v in variable_fields.items():
                new_key = f"{k}_{rec_index}"
                flattened[new_key] = v
        else:
            sorted_fields = sorted(variable_fields.items())
            for order_index, (k, v) in enumerate(sorted_fields, start=1):
                new_key = f"{k}_{rec_index}.{order_index}"
                flattened[new_key] = v

    return flattened


class RedisGenericMergePipeline:
    def __init__(self, redis_url):
        self.redis_url = redis_url

    @classmethod
    def from_crawler(cls, crawler):
        redis_url = crawler.settings.get("REDIS_URL", "redis://localhost:6379")
        return cls(redis_url=redis_url)

    def open_spider(self, spider):
        self.client = redis.StrictRedis.from_url(
            self.redis_url, decode_responses=True)
        self.key_prefix = spider.config.get("key_prefix", "scraped_item")

    def process_item(self, item, spider):
        key_fields = spider.config.get("key_fields", "")
        try:
            key_parts = [str(item[field]) for field in key_fields]
            redis_field = "::".join(key_parts)
        except KeyError as e:
            spider.logger.warning(
                f"[RedisPipeline] Missing key field: {e} in item: {item}")
            return item

        redis_key = self.key_prefix if self.key_prefix else spider.name

        stored = self.client.hget(redis_key, redis_field)
        if stored:
            try:
                records = json.loads(stored)
                if isinstance(records, dict):  # if old saved as dict (single), wrap in list
                    records = [records]
                elif not isinstance(records, list):
                    records = []
            except Exception:
                records = []
        else:
            records = []

        # Check if exact item already exists
        already_exists = any(
            all(rec.get(k) == item.get(k) for k in item.keys())
            for rec in records
        )

        if not already_exists:
            records.append(item)

        flattened = flatten_records(records)
        self.client.hset(redis_key, redis_field, json.dumps(flattened))

        return flattened
