import json
import logging

import fakeredis

logger = logging.getLogger(__name__)

class DuoCache:
    def __init__(self):
        self.client = fakeredis.FakeRedis(decode_responses=True)

    def make_key(self, lang):
        return f"Duolingo:lang:{lang}"

    def get(self, lang):
        """Return the cached response dictionary, or None."""
        # Convert a cached JSON string back to a dictionary.
        key = self.make_key(lang)
        value = self.client.get(key)
        if value is None:
            logger.debug(f"Cache MISS: {key}")
            return None
        logger.debug(f"Cache HIT: {key}")
        return json.loads(value)

    def set(self, lang, response):
        """Cache the response dictionary for 90 seconds."""
        key = self.make_key(lang)
        self.client.set(key, json.dumps(response), ex=90)
        logger.debug(f"Cached result: {key}")

    def invalidate(self):
        """Remove all cached language retrievals."""
        self.client.flushdb()
        logger.debug(f"Cache invalidated")

    def get_key(self, key):
        value = self.client.get(key)
        logger.debug(f"Cache {'HIT' if value else 'MISS'}: {key}")
        return json.loads(value) if value else None

    def set_key(self, key, response, ex=90):
        self.client.set(key, json.dumps(response), ex=ex)