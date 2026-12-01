import json
import logging

import fakeredis

logger = logging.getLogger(__name__)


class MovieCache:
    def __init__(self):
        self.client = fakeredis.FakeRedis(decode_responses=True)

    def make_key(self, lang):
        return f"Duolingo:lang:{lang}"

    def get(self, lang):
        """Return the cached response dictionary, or None."""
        # TODO: get the key and log HIT or MISS at DEBUG.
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
        # TODO: convert the response to JSON and store it with ex=90.
        key = self.make_key(lang)
        self.client.set(key, json.dumps(response), ex=90)
        logger.debug(f"Cached result: {key}")

    def invalidate(self):
        """Remove all cached language retrievals."""
        # TODO: clear this dedicated FakeRedis cache and log at DEBUG.
        self.client.flushdb()
        logger.debug(f"Cache invalidated")