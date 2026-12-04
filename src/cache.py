import json
import logging

import fakeredis

logger = logging.getLogger(__name__)

class DuoCache:
    def __init__(self):
        self.client = fakeredis.FakeRedis(decode_responses=True)

    def make_key(self, lang):
        return f"Duolingo:lang:{lang}"

    import json
    import logging

    import fakeredis

    logger = logging.getLogger(__name__)

    class DuoCache:
        def __init__(self):
            self.client = fakeredis.FakeRedis(decode_responses=True)

        def make_key(self, endpoint, **params):
            encoded_params = json.dumps(params, sort_keys=True)
            return f"Duolingo:{endpoint}:{encoded_params}"

        def get(self, keys):
            """Return the cached response dictionary, or None."""
            # Convert a cached JSON string back to a dictionary.
            key = self.make_key(keys)
            value = self.client.get(key)
            if value is None:
                logger.debug(f"Cache MISS: {key}")
                return None
            logger.debug(f"Cache HIT: {key}")
            return json.loads(value)

        def set(self, keys, response):
            """Cache the response dictionary for 90 seconds."""
            key = self.make_key(keys)
            self.client.set(key, json.dumps(response), ex=90)
            logger.debug(f"Cached result: {key}")

        def invalidate(self):
            """Remove all cached language retrievals."""
            self.client.flushdb()
            logger.debug(f"Cache invalidated")
    def get(self, keys):
        """Return the cached response dictionary, or None."""
        # Convert a cached JSON string back to a dictionary.
        key = self.make_key(keys)
        value = self.client.get(key)
        if value is None:
            logger.debug(f"Cache MISS: {key}")
            return None
        logger.debug(f"Cache HIT: {key}")
        return json.loads(value)

    def set(self, keys, response):
        """Cache the response dictionary for 90 seconds."""
        key = self.make_key(keys)
        self.client.set(key, json.dumps(response), ex=90)
        logger.debug(f"Cached result: {key}")

    def invalidate(self):
        """Remove all cached language retrievals."""
        self.client.flushdb()
        logger.debug(f"Cache invalidated")