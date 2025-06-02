import json
import re
from collections import defaultdict
from .storage_pipelines.csv_export import CsvExportPipeline
from .storage_pipelines.json_export import JsonExportPipeline
import redis

DATA_STORE_PIPELINES = {
    'json': JsonExportPipeline,
    'csv': CsvExportPipeline,
    # 'sql': 'SQLExportPipeline',  # for future use
}


def flatten_records(records):
    if not records:
        return {}

    def make_hashable(v):
        return tuple(v) if isinstance(v, list) else v

    # Step 1: Find all keys
    all_keys = set().union(*(rec.keys() for rec in records))

    # Step 2: Identify common values
    common = {}
    for key in all_keys:
        values = [rec.get(key) for rec in records if key in rec]
        if len(set(make_hashable(v) for v in values)) == 1:
            common[key] = values[0]

    # Step 3: Group non-common values
    field_buckets = defaultdict(list)
    for rec in records:
        for k, v in rec.items():
            if k not in common:
                field_buckets[k].append(v)

    # Step 4: Flatten field values uniformly
    flattened = dict(common)
    # matches menu_1, menu_2_link, etc.
    menu_pattern = re.compile(r"menu_\d+(_link)?$")

    for key, values in field_buckets.items():
        base_key = key  # do not strip level
        flat_values = []
        for v in values:
            if isinstance(v, list):
                flat_values.extend(v)
            else:
                flat_values.append(v)

        unique_values = list(dict.fromkeys(flat_values))  # preserve order

        if menu_pattern.match(base_key):
            flattened[base_key] = sorted(set(unique_values))
        elif len(unique_values) == 1:
            flattened[base_key] = unique_values[0]
        else:
            flattened[base_key] = sorted(set(unique_values))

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
        self.key_hash = spider.config.get("key_hash", "scraped_item")

    def process_item(self, item, spider):
        key_fields = spider.config.get("key_fields", "")
        try:
            key_parts = [str(item[field]) for field in key_fields]
            redis_field = "::".join(key_parts)
        except KeyError as e:
            spider.logger.warning(
                f"[RedisPipeline] Missing key field: {e} in item: {item}")
            return item

        redis_key = self.key_hash if self.key_hash else spider.name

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
        else:
            spider.logger.debug(
                f"Duplicate item skipped: {item.get('product_link', 'unknown link')}")

        # filter_fields = [
        #     field["name"].lower().replace(" ", "_")
        #     for field in spider.config.get("filters", {}).get("fields", [])
        # ]

        # flattened = flatten_records(records, filter_fields)
        flattened = flatten_records(records)
        self.client.hset(redis_key, redis_field, json.dumps(flattened))

        return flattened


class StorageRouterPipeline:
    def __init__(self, crawler):
        self.crawler = crawler
        # self.data_store_format = crawler.spider.config.get(
        #     'data_store_format', 'json')
        self.pipeline = None
        if crawler.spider is not None:
            self.data_store_format = crawler.spider.config.get(
                "data_store_format", "json")
        else:
            # Use default when not running from a spider (e.g., scrapy shell)
            self.data_store_format = "json"

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def open_spider(self, spider):

        pipeline_class = DATA_STORE_PIPELINES.get(
            self.data_store_format.lower())
        if not pipeline_class:
            spider.logger.warning(
                f"No pipeline configured for format: {self.data_store_format}, defaulting to JsonExportPipeline"
            )
            pipeline_class = JsonExportPipeline

        self.pipeline = pipeline_class()
        if hasattr(self.pipeline, 'open_spider'):
            self.pipeline.open_spider(spider)

    def close_spider(self, spider):
        if hasattr(self.pipeline, 'close_spider'):
            self.pipeline.close_spider(spider)

    def process_item(self, item, spider):
        return self.pipeline.process_item(item, spider)
