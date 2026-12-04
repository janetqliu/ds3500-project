import logging

import pandas as pd
import requests
import streamlit as st

from api_client import fetch_records
from charts import recall_by_dow_chart

LANG_NAMES = {"en": "English", "es": "Spanish", "fr": "French",
              "de": "German", "it": "Italian", "pt": "Portuguese"}


logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

st.title("Duolingo Language Learning Data Explorer")
st.write("Explore summaries and trends from Duolingo's student learning trace data.")

st.header("Our Dataset")
st.write("This application explores Duolingo's spaced-repetition learning traces: about 13 million records of learners practicing words in six languages (English, Spanish, French, German, Italian, Portuguese). Each record shows how often a learner had seen and answered a word correctly before a session, and what share of the word's appearances they recalled in that session.")

try:
    records = fetch_records("/data", {"limit": 5})
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve data: {error}")
    st.error("Cannot load data. Check that the API is running.")

if not records["data"]:
    st.info("No data available yet. Upload a CSV first.")
else:
    duo_df = pd.DataFrame(records["data"])
    st.dataframe(duo_df, hide_index=True)
    logger.info(f"Displayed sample data: rows={len(duo_df)}")


st.header("Does recall change by day of the week?")

try:
    result = fetch_records("/stats/recall-by-day-of-week")
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve day-of-week summary: {error}")
    st.error("Cannot load day-of-week data. Check that the API is running.")
    st.stop()

if not result or not result.get("by_language"):
    st.info("No data available yet. Upload a CSV first.")
else:
    dow = pd.DataFrame(result["by_language"])
    dow["language"] = dow["learning_language"].map(LANG_NAMES)
    dow_overall = pd.DataFrame(result["overall"])

    st.altair_chart(recall_by_dow_chart(dow, dow_overall), use_container_width=True)
    st.caption("Click a language in the legend to highlight it.")
    logger.info(f"Displayed day-of-week chart: languages={dow['language'].nunique()}")

