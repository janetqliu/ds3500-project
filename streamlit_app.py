import logging

import pandas as pd
import requests
import streamlit as st

from api_client import fetch_records
from charts import recall_by_dow_chart
from charts import recall_by_time_chart, word_recall_chart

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



st.header("Word difficulty and forgetting")
st.write("Pick a language to see which words learners struggle with most, and how much they forget the longer they go without practicing.")

lang_code = st.selectbox(
    "Learning language",
    options=list(LANG_NAMES),
    format_func=lambda code: LANG_NAMES[code],
    index=list(LANG_NAMES).index("es"),
)

language = LANG_NAMES[lang_code]

st.subheader(f"Which {language} words are hardest and easiest to remember?")

col1, col2 = st.columns(2)

with col1:
    order_label = st.radio("Show", ["Hardest words", "Easiest words"], horizontal=True)
with col2:
    word_limit = st.slider("Number of words", 5, 25, 10)
order = "asc" if order_label == "Hardest words" else "desc"

try:
    words = fetch_records("/languages/words",
                          {"lang": lang_code, "limit": word_limit, "order": order})
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve words: {error}")
    st.error("Cannot load word data. Check that the API is running.")
    words = None

if words:
    words_df = pd.DataFrame(words)
    st.altair_chart(word_recall_chart(words_df, f"{order_label} in {language}"),
                    use_container_width=True)
    st.caption("Only words practiced at least 20 times are included.")
    logger.info(f"Displayed words: lang={lang_code}, order={order}, rows={len(words_df)}")
elif words is not None:
    st.info("No words have enough practice records for this language yet.")

st.subheader(f"Does {language} recall drop the longer learners go without practicing?")


try:
    buckets = fetch_records("/languages/recall-by-time", {"lang": lang_code})
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve recall by time: {error}")
    st.error("Cannot load forgetting-curve data. Check that the API is running.")
    buckets = None

if buckets:
    time_df = pd.DataFrame(buckets)
    st.altair_chart(recall_by_time_chart(time_df, language), use_container_width=True)
    st.caption("Each point is the average recall for practice that came a certain amount of time after the learner last saw the word.")
    logger.info(f"Displayed forgetting curve: lang={lang_code}, buckets={len(time_df)}")
elif buckets is not None:
    st.info("No forgetting-curve data for this language yet.")