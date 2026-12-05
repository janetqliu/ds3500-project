import logging

import pandas as pd
import requests
import streamlit as st

from api_client import fetch_records
from charts import recall_by_dow_chart, historical_accuracy_by_language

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

st.header("How does historical accuracy vary by language?")

try:
    stats = [
        fetch_records("/data/stats", {"lang": lang})
        for lang in LANG_NAMES
    ]
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve historical accuracy: {error}")
    st.error("Cannot load historical accuracy data. Check that the API is running.")
    st.stop()

accuracy_df = pd.DataFrame(stats).dropna(subset=["historical_accuracy"])
if accuracy_df.empty:
    st.info("No historical accuracy data available yet.")
else:
    accuracy_df["learning_language"] = accuracy_df["language"].map(LANG_NAMES)
    st.altair_chart(historical_accuracy_by_language(accuracy_df), use_container_width=True)

# st.header("Which genres have the highest average ratings?")
# min_movies = st.slider("Minimum movies per genre", 1, 6, 3)

# try:
#     records = fetch_records("/analysis/genres", {"min_movies": min_movies})
# except requests.RequestException as error:
#     logger.warning(f"Cannot retrieve genre summary: {error}")
#     st.error("Cannot load genre data. Check that the API is running.")
#     st.stop()

# if not records:
#     st.info("No genres match this minimum movie count.")
# else:
#     genre_df = pd.DataFrame(records)
#     st.dataframe(genre_df, hide_index=True)
#     st.bar_chart(genre_df, x="genre", y="average_rating")
#     logger.info(f"Displayed genre summary: groups={len(genre_df)}")

# st.header("How have ratings changed over time?")
# window = st.slider("Rolling window (yearly observations)", 1, 6, 3)

# try:
#     records = fetch_records("/analysis/years", {"window": window})
# except requests.RequestException as error:
#     logger.warning(f"Cannot retrieve yearly analysis: {error}")
#     st.error("Cannot load yearly data. Check that the API is running.")
#     st.stop()

# if not records:
#     st.info("No data matches this window.")
# else:
#     year_df = pd.DataFrame(records)
#     st.dataframe(year_df, hide_index=True)
#     st.line_chart(year_df, x="release_year", y=["average_rating", "rolling_rating"])
#     logger.info(f"Displayed {len(year_df)} with window of {window}")


# st.header("Which movies meet your minimum rating?")
# min_rating = st.slider("Minimum movie rating", 0.0, 10.0, 8.0, 0.5)
# try:
#     records = fetch_records("/movies/filter", {"min_rating": min_rating})
# except requests.RequestException as error:
#     logger.warning(f"Cannot retrieve filtered movies: {error}")
#     st.error(f"Cannot load movie data. Check that the API is running.")
#     st.stop()

# if not records:
#     st.info(f"No movies match this minimum rating.")
# else:
#     movies_df = pd.DataFrame(records)
#     st.dataframe(movies_df, hide_index=True)
#     logger.info(f"Displayed {len(movies_df)} rows with minimum rating {min_rating}")
