import logging

import pandas as pd
import requests
import streamlit as st

from api_client import fetch_records

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

st.title("Duolingo Language Learning Data Explorer")
st.write("Explore summaries and trends from Duolingo's student learning trace data.")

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