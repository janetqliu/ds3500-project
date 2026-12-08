import logging
import streamlit as st
import requests
from streamlit.errors import StreamlitSecretNotFoundError

logger = logging.getLogger(__name__)

DEFAULT_API_URL = "http://127.0.0.1:8000"
try:
    API_URL = st.secrets.get("API_URL", DEFAULT_API_URL)
except StreamlitSecretNotFoundError:
    API_URL = DEFAULT_API_URL


def fetch_records(endpoint, params=None):
    response = requests.get(
        f"{API_URL}{endpoint}", params=params, timeout=10
    )
    response.raise_for_status()
    records = response.json()
    logger.debug(f"Fetched {endpoint}: rows={len(records)}")
    return records


def post_records(path, payload):
    """POST JSON to the API and return the parsed response."""
    response = requests.post(f"{API_URL}{path}", json=payload, timeout=10)
    response.raise_for_status()
    return response.json()
