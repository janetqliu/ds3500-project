import logging

import pandas as pd
import requests
import streamlit as st

from api_client import fetch_records
from charts import accuracy_by_interface_chart, accuracy_by_language_chart, recall_by_dow_chart
from charts import recall_by_time_chart, word_recall_chart


LANG_NAMES = {"en": "English", "es": "Spanish", "fr": "French",
              "de": "German", "it": "Italian", "pt": "Portuguese"}


logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

st.set_page_config(layout="wide")

st.markdown(
    """
    <style>
        .block-container {
            max-width: 1100px;
            padding-top: 2rem;
            padding-bottom: 2rem;
            margin: auto;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Duolingo Language Learning Data Explorer")
st.write("Explore summaries and trends from Duolingo's student learning trace data.")

st.header("Our Dataset")
st.write("This application explores Duolingo's spaced-repetition learning traces: about 13 million records of learners practicing words in six languages (English, Spanish, French, German, Italian, Portuguese). Each record shows how often a learner had seen and answered a word correctly before a session, and what share of the word's appearances they recalled in that session.")

try:
    records = fetch_records("/data", {"limit": 5})
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve data: {error}")
    st.error("Cannot load data. Check that the API is running.")
    st.stop()

if not records["data"]:
    st.info("No data available yet. Upload a CSV first.")
else:
    duo_df = pd.DataFrame(records["data"])
    st.dataframe(duo_df, hide_index=True)
    logger.info(f"Displayed sample data: rows={len(duo_df)}")


st.header("Practice Accuracy by Learning Language")
accuracy_options = {"Historical Accuracy": "historical_accuracy", "Session Accuracy": "session_accuracy"}
metric_title = st.radio("Accuracy measure for both charts", list(accuracy_options), horizontal=True)
metric = accuracy_options[metric_title]
if metric == "historical_accuracy":
    st.caption("Historical accuracy is the share of prior word attempts answered correctly.")
else:
    st.caption("Session accuracy is the share of word attempts answered correctly in the recorded sessions.")

try:
    stats = [fetch_records("/data/stats", {"lang": code}) for code in LANG_NAMES]
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve accuracy by learning language: {error}")
    st.error("Cannot load accuracy by learning language. Check that the API is running.")
    stats = None

try:
    interface_stats = fetch_records("/languages/accuracy-by-interface", {"lang": "en"})
except requests.RequestException as error:
    logger.warning(f"Cannot retrieve accuracy by interface language: {error}")
    interface_stats = None

accuracy_values = [0.85, 0.95]

english_average = None
if stats is not None:
    language_accuracy = pd.DataFrame([row for row in stats if row["record_count"]])
    if not language_accuracy.empty:
        language_accuracy["language"] = language_accuracy["language"].replace(LANG_NAMES)
        language_accuracy["accuracy"] = language_accuracy[metric]
        english_average = next((row[metric] for row in stats if row["language"] == "en"), None)
        if language_accuracy["accuracy"].notna().any():
            st.altair_chart(accuracy_by_language_chart(language_accuracy, metric_title, accuracy_values),
                            use_container_width=True)
        else:
            st.info(f"No {metric_title.lower()} data is available for these languages.")
        table = language_accuracy[["language", "accuracy", "record_count"]].rename(columns={
            "language": "Learning Language", "accuracy": metric_title, "record_count": "Lesson Count",
        })
        st.dataframe(table.style.format({metric_title: "{:.2%}"}, na_rep="—"), hide_index=True)
    else:
        st.info("No accuracy data is available yet.")


st.header("Does English practice accuracy vary by interface language?")

if interface_stats is None:
    st.error("Cannot load practice accuracy. Check that the API is running.")
elif interface_stats:
    interface_accuracy = pd.DataFrame(interface_stats)
    if metric in interface_accuracy and interface_accuracy[metric].notna().any():
        interface_accuracy["ui_language"] = interface_accuracy["ui_language"].replace(LANG_NAMES)
        attempts = "historical_attempts" if metric == "historical_accuracy" else "attempts"
        learners = "historical_learners" if metric == "historical_accuracy" else "learners"
        interface_accuracy = interface_accuracy.assign(
            accuracy=interface_accuracy[metric], word_attempts=interface_accuracy[attempts],
            learner_count=interface_accuracy[learners],
        )
        st.altair_chart(
            accuracy_by_interface_chart(interface_accuracy, metric_title, accuracy_values, english_average),
            use_container_width=True,
        )
        if pd.notna(english_average):
            st.caption(f"Dashed line shows overall English {metric_title.lower()} ({english_average:.2%}).")
        group_accuracy = interface_accuracy["accuracy"].dropna()
        if len(group_accuracy) > 1:
            gap = 100 * (group_accuracy.max() - group_accuracy.min())
            st.caption(f"The highest and lowest interface groups differ by {gap:.2f} percentage points.")
    else:
        st.info(f"No English {metric_title.lower()} data is available by interface language.")
else:
    st.info("No English practice accuracy data is available yet.")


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
    st.caption("Click a language in the legend to highlight it.")
    dow = pd.DataFrame(result["by_language"])
    dow["language"] = dow["learning_language"].map(LANG_NAMES)
    dow_overall = pd.DataFrame(result["overall"])

    st.altair_chart(recall_by_dow_chart(dow, dow_overall), use_container_width=True)
    logger.info(f"Displayed day-of-week chart: languages={dow['language'].nunique()}")


st.header("Word difficulty and forgetting")
st.write("Pick a language to see which words learners struggle with most, and how much they forget the longer they go without practicing.")

lang_code = st.selectbox(
    "Learning language",
    options=list(LANG_NAMES),
    format_func=lambda code: LANG_NAMES[code],
    index=list(LANG_NAMES).index("es"),
)

language = LANG_NAMES[lang_code]

left, right = st.columns(2, gap="large")

with left:
    st.subheader(f"Which {language} words are hardest and easiest to remember?")

    chart_area = st.container()  

    order_label = st.radio("Show", ["Hardest words", "Easiest words"], horizontal=True)
    word_limit = st.slider("Number of words", 5, 25, 10)
    order = "asc" if order_label == "Hardest words" else "desc"

    with chart_area:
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
            logger.info(f"Displayed words: lang={lang_code}, order={order}, rows={len(words_df)}")
        elif words is not None:
            st.info("No words have enough practice records for this language yet.")
    st.caption("Only words practiced at least 20 times are included.")

with right:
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
        st.caption("Each point is the average recall for practice that came a certain "
                   "amount of time after the learner last saw the word.")
        logger.info(f"Displayed forgetting curve: lang={lang_code}, buckets={len(time_df)}")
    elif buckets is not None:
        st.info("No forgetting-curve data for this language yet.")
