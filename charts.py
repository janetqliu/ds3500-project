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
        title="Mean Recall by Day of Week", height=400
    )

def historical_accuracy_by_language(accuracy: pd.DataFrame) -> alt.Chart:
    chart = alt.Chart(accuracy).mark_bar(clip=True).encode(
        x=alt.X('learning_language:N', title='Learning Language', sort='-y'),
        y=alt.Y('historical_accuracy:Q',
                scale=alt.Scale(domain=[0.85, 0.95], zero=False),
                axis=alt.Axis(format='.0%'),
                title='Historical Accuracy'),
        y2=alt.Y2(datum=0.80),
        tooltip=[
            alt.Tooltip('learning_language:N', title='Learning Language'),
            alt.Tooltip('historical_accuracy:Q',
                        title='Historical Accuracy',
                        format='.2%')
        ]
    ).properties(
        title='Historical Accuracy by Learning Language',
        width=300,
        height=400
    )

    return chart

# trendline to see which months the app is used the most (via rows)
# or if there is sa trend of usage on certain times