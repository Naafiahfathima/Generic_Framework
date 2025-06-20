from scrapy.http import HtmlResponse


class CacheMiddleware:
    """
    Middleware to serve cached HTML responses if available.
    """

    def process_request(self, request, spider):
        """
        Serve cached HTML if present in request.meta['cached_html'].
        """
        if not getattr(spider, "cache_data", True):
            return None

        if "cached_html" in request.meta:
            spider.logger.info(f"[CACHE SERVED] {request.url}")
            body = request.meta.pop("cached_html")
            return HtmlResponse(
                url=request.url,
                body=body,
                encoding="utf-8",
                request=request
            )

        return None
