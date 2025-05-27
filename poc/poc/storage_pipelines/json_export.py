import json
from collections import OrderedDict

import redis
from poc.utils import extract_and_filter_records


class JsonExportPipeline:
    def __init__(self):
        self.redis_client = redis.Redis(host='localhost', port=6379, db=0)
        self.output_file = None

    def open_spider(self, spider):
        config_base = getattr(spider, 'config_file_basename', 'output')
        self.output_file = f"{config_base}.json"

    def close_spider(self, spider):
        redis_hash_key = spider.config.get('key_hash', spider.name)
        fields_to_include = spider.config.get('fields_to_export', [])

        filtered_records = extract_and_filter_records(
            redis_client=self.redis_client,
            redis_hash_key=redis_hash_key,
            fields_to_include=fields_to_include,
            logger=spider.logger
        )

        if fields_to_include:
            ordered_records = [
                OrderedDict((k, rec.get(k, "")) for k in fields_to_include)
                for rec in filtered_records
            ]
        else:
            ordered_records = filtered_records

        with open(self.output_file, 'w', encoding='utf-8') as f:
            json.dump(ordered_records, f, indent=2, ensure_ascii=False)

        spider.logger.info(
            f"Exported {len(filtered_records)} records to {self.output_file}")

    def process_item(self, item, spider):
        return item
