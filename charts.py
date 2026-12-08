import altair as alt
import pandas as pd

DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday",
             "Friday", "Saturday", "Sunday"]
DOW_INDEX = {d: i for i, d in enumerate(DOW_ORDER)}


def recall_by_dow_chart(dow: pd.DataFrame, dow_overall: pd.DataFrame) -> alt.LayerChart:
    """Per-language mean recall by day of week, with an overall average overlay."""
    # Numeric day index so lines connect Monday -> Sunday instead of alphabetically
    dow = dow.assign(dow_idx=dow["day_of_week"].map(DOW_INDEX))
    dow_overall = dow_overall.assign(dow_idx=dow_overall["day_of_week"].map(DOW_INDEX))

    dow_languages = sorted(dow["language"].dropna().unique())
    dow_select = alt.selection_point(fields=["language"], bind="legend")

    x_enc = alt.X("day_of_week:O", sort=DOW_ORDER, title="Day of Week",
                  axis=alt.Axis(labelAngle=0))
    y_enc = alt.Y("mean_recall:Q", scale=alt.Scale(zero=False, padding=20),
                  axis=alt.Axis(format=".1%"), title="Mean Recall")
    order_enc = alt.Order("dow_idx:Q")

    lang_lines = alt.Chart(dow).mark_line(point=True, strokeWidth=2.5).encode(
        x=x_enc,
        y=y_enc,
        order=order_enc,
        color=alt.Color("language:N", title="Learning Language",
                        scale=alt.Scale(domain=dow_languages)),
        opacity=alt.condition(dow_select, alt.value(1), alt.value(0.15)),
        tooltip=["language:N", "day_of_week:N",
                 alt.Tooltip("mean_recall:Q", format=".2%"),
                 alt.Tooltip("n_obs:Q", format=",")],
    ).add_params(dow_select)

    overall_line = alt.Chart(dow_overall).mark_line(
        color="black", strokeWidth=2,
        point=alt.OverlayMarkDef(color="black", filled=True, size=40),
    ).encode(
        x=x_enc,
        y=y_enc,
        order=order_enc,
        strokeDash=alt.StrokeDash(
            "series:N",
            scale=alt.Scale(domain=["All languages"], range=[[6, 4]]),
            legend=alt.Legend(title=None, symbolType="circle"),
        ),
        tooltip=[alt.Tooltip("day_of_week:N", title="Day"),
                 alt.Tooltip("mean_recall:Q", format=".2%", title="Overall Mean Recall"),
                 alt.Tooltip("n_obs:Q", format=",", title="Observations")],
    ).transform_calculate(series="'All languages'")

    return (lang_lines + overall_line).properties(
        title="Mean Recall by Day of Week", height=300
    )

def historical_accuracy_by_language(dow: pd.DataFrame) -> alt.Chart:
    chart = alt.Chart(dow).mark_bar().encode(
        x=alt.X('learning_language:N', title='Learning Language', sort='-y'),
        y=alt.Y('mean(history_accuracy):Q',
                scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format='.0%'),
                title='Mean Historical Accuracy'),
        tooltip=[
            alt.Tooltip('learning_language:N', title='Learning Language'),
            alt.Tooltip('mean(history_accuracy):Q',
                        title='Mean Historical Accuracy',
                        format='.2%')
        ]
    ).properties(
        title='Mean Historical Accuracy by Learning Language',
        width=300,
        height=300
    )

    return chart


def accuracy_by_language_chart(accuracy, metric_title, domain) -> alt.Chart:
    """Compare accuracy across learning languages, highlighting English."""
    return alt.Chart(accuracy).mark_circle(size=130).encode(
        x=alt.X("accuracy:Q", title=metric_title,
                scale=alt.Scale(domain=domain, nice=False), axis=alt.Axis(format=".0%")),
        y=alt.Y("language:N", title="Learning Language", sort=accuracy["language"].tolist()),
        opacity=alt.condition(alt.datum.language == "English", alt.value(1), alt.value(0.45)),
        tooltip=[alt.Tooltip("language:N", title="Learning Language"),
                 alt.Tooltip("accuracy:Q", title=metric_title, format=".2%"),
                 alt.Tooltip("record_count:Q", title="Lesson Count", format=",")],
    ).properties(height=alt.Step(25))


def accuracy_by_interface_chart(accuracy, metric_title, domain, english_average):
    """Compare English accuracy across interface languages against the overall rate."""
    accuracy_axis = alt.X("accuracy:Q", title=metric_title,
                          scale=alt.Scale(domain=domain, nice=False), axis=alt.Axis(format=".0%"))
    dots = alt.Chart(accuracy).mark_circle(size=130).encode(
        x=accuracy_axis,
        y=alt.Y("ui_language:N", title="Interface Language", sort="ascending"),
        tooltip=[alt.Tooltip("ui_language:N", title="Interface Language"),
                 alt.Tooltip("accuracy:Q", title=metric_title, format=".2%"),
                 alt.Tooltip("word_attempts:Q", title="Word Attempts", format=","),
                 alt.Tooltip("learner_count:Q", title="Learners", format=",")],
    ).properties(height=alt.Step(25))
    if pd.isna(english_average):
        return dots

    average = pd.DataFrame({"accuracy": [english_average]})
    rule = alt.Chart(average).mark_rule(strokeDash=[5, 4]).encode(
        x=accuracy_axis,
        tooltip=alt.Tooltip("accuracy:Q", title="Overall English Accuracy", format=".2%"),
    )
    return rule + dots


TIME_ORDER = ["under 1 day", "1-7 days", "1-4 weeks", "1 month+"]
TIME_INDEX = {t: i for i, t in enumerate(TIME_ORDER)}


def word_recall_chart(words: pd.DataFrame, title: str) -> alt.Chart:
    """Horizontal bar chart of words ranked by average recall."""
    return alt.Chart(words).mark_bar().encode(
        x=alt.X("avg_recall:Q", title="Average Recall",
                scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".0%")),
        y=alt.Y("word:N", sort=None, title="Word"),
        tooltip=[alt.Tooltip("word:N", title="Word"),
                 alt.Tooltip("avg_recall:Q", format=".1%", title="Average Recall"),
                 alt.Tooltip("records:Q", format=",", title="Times Practiced")],
    ).properties(title=title, height=alt.Step(25))


def recall_by_time_chart(buckets: pd.DataFrame, language: str) -> alt.Chart:
    """Line chart of average recall by time since last practice (the forgetting curve)."""
    buckets = buckets.assign(bucket_idx=buckets["time_since_practice"].map(TIME_INDEX))
    return alt.Chart(buckets).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("time_since_practice:O", sort=TIME_ORDER, title="Time Since Last Practice",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("avg_recall:Q", scale=alt.Scale(zero=False, padding=20),
                axis=alt.Axis(format=".1%"), title="Average Recall"),
        order=alt.Order("bucket_idx:Q"),
        tooltip=[alt.Tooltip("time_since_practice:N", title="Time Since Practice"),
                 alt.Tooltip("avg_recall:Q", format=".2%", title="Average Recall"),
                 alt.Tooltip("records:Q", format=",", title="Records")],
    ).properties(title=f"Forgetting Curve: {language}", height=300)

PRACTICE_ORDER = ["1", "2-3", "4-7", "8-15", "16+"]


def recall_by_practice_chart(practice: pd.DataFrame, language: str) -> alt.LayerChart:
    """Bar chart of average recall by how many times the word was seen before."""
    base = alt.Chart(practice).encode(
        x=alt.X("times_seen:O", sort=PRACTICE_ORDER, title="Times Seen Before",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("avg_recall:Q", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format=".0%"), title="Average Recall"),
        tooltip=[alt.Tooltip("times_seen:N", title="Times Seen Before"),
                 alt.Tooltip("avg_recall:Q", format=".2%", title="Average Recall"),
                 alt.Tooltip("records:Q", format=",", title="Records")],
    )
    bars = base.mark_bar()
    labels = base.mark_text(dy=-8).encode(text=alt.Text("avg_recall:Q", format=".1%"))
    return (bars + labels).properties(title=f"Recall by Practice: {language}", height=300)
