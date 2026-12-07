# ⑦ Dashboard page "Overview": how bad is each of the 10 categories, and is it getting worse? (Why: later pages.)
#
# From the whole to the parts, all driven by one month picker:
#   KPI cards      q10  all 10 categories together: reviews per day and low-star rate, vs last month / last year
#   6 months       q10  all 10 together: low-star and other reviews per month
#   By category    q10  the same KPIs per category
#   Shares         q13  1-5 star reviews per category (100% bars)
#                  q11  low-star reviews split by good / mid / bad products per category (100% bars)
#   Trend          q10 + q12  low-star rate and share of products in alert per category, 6 months
# Default month 2023-03: from 2023-04 on, reviews were not all collected (all 10 categories drop at once).
import altair as alt
import pandas as pd
import streamlit as st

from data import duck

LATEST = "2023-03"                       # latest month with complete data
COLORS = {"Baby": "#4e79a7", "Beauty": "#f28e2b", "Electronics": "#76b7b2", "Grocery": "#59a14f",
          "Health": "#edc948", "Home": "#b07aa1", "Office": "#ff9da7", "Pet": "#9c755f",
          "Sports": "#bab0ac", "Toys": "#2f4b7c"}           # one fixed color per category on every chart
CAT = alt.Scale(domain=list(COLORS), range=list(COLORS.values()))
STARS = alt.Scale(domain=["1★", "2★", "3★", "4★", "5★"],            # red = bad, gray = neutral, green = good
                  range=["#b2182b", "#ef8a62", "#d9d9d9", "#a1d99b", "#31a354"])
LEGEND = alt.Legend(orient="top", offset=4, padding=0)   # legend right above the bars, little white space
TIERS = alt.Scale(domain=["good", "mid", "bad"], range=["#c6dbef", "#6baed6", "#08519c"])
LOW, REST, UP, DOWN = "#d62728", "#d9d9d9", "#d62728", "#2ca02c"   # red only for low-star / getting worse
TOP_H, GAP = 260, 16      # the two cards (with a gap) are as tall as the 6-month chart beside them


def short(df):
    return df.assign(category=df.category.str.split("_").str[0])        # Beauty_and_Personal_Care -> Beauty


def lines(*sentences):
    """Text for a title's ? tooltip: one sentence per line (two spaces + newline = line break in markdown)."""
    return "  \n".join(sentences)


def shift(month, k):
    return (pd.Timestamp(month + "-01") - pd.DateOffset(months=k)).strftime("%Y-%m")


def render():
    kpi = short(duck("q10"))
    months = sorted(kpi.year_month[kpi.year_month >= "2018-01"].unique(), reverse=True)
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    month = right.selectbox("Month", months, index=months.index(LATEST),
                            format_func=lambda m: f"{m} (incomplete data)" if m > LATEST else m)
    left.title(f"Overview of the Reviews — {month}")
    left.markdown("Low-star = 1 or 2 stars.")
    if month > LATEST:
        st.warning("Reviews from 2023-04 on were not all collected. Compare these months with care.")
    totals = by_month(kpi)
    side, main = st.columns([1, 4])
    with side:
        st.subheader(month)
        cards(totals, month)
    with main:
        st.subheader(f"Reviews Trend — last 6 months ({shift(month, 5)} to {month})",
                     help=lines("Number on top: total daily reviews of the month.",
                                "White %: low-star rate of the month."))
        stacked(totals, month)
    table(kpi, month)
    shares(kpi, month)
    trend(kpi, month)


def by_month(kpi):
    """All 10 categories together, per month: reviews and low-star reviews per day, low-star rate."""
    t = kpi.assign(low_per_day=kpi.n_low / kpi.days).groupby("year_month")
    t = t.agg(per_day=("reviews_per_day", "sum"), low_per_day=("low_per_day", "sum"), n=("n_reviews", "sum"),
              low=("n_low", "sum"))
    return t.assign(rate=t.low / t.n)


def change(v, unit, period, good_if_up):
    """A small colored tag such as ↑ +5.3% MoM: green when the change is good, red when bad."""
    fg, bg = ("#137333", "#e6f4ea") if (v > 0) == good_if_up else ("#c5221f", "#fce8e6")
    text = f"{'↑' if v > 0 else '↓'} {v:+.{2 if unit == ' pp' else 1}f}{unit} {period}"
    return f'<span style="color:{fg};background:{bg};border-radius:4px;padding:1px 6px;margin-right:4px">{text}</span>'


def card(label, value, mom, yoy):
    """HTML of one KPI card: label, number, then the two changes. It fills its share of the column's height."""
    return (f'<div style="flex:1;border:1px solid rgba(128,128,128,.3);border-radius:8px;padding:8px 14px;'
            f'display:flex;flex-direction:column;justify-content:center;line-height:1.2">'
            f'<div style="font-size:.85rem;opacity:.7">{label}</div>'
            f'<div style="font-size:1.8rem;font-weight:600;margin:2px 0 6px">{value}</div>'
            f'<div style="font-size:.78rem">{mom}{yoy}</div></div>')


def cards(tot, month):
    now, prev, ago = tot.loc[month], tot.loc[shift(month, 1)], tot.loc[shift(month, 12)]
    daily = card("Daily reviews", f"{now.per_day:,.0f}",
                 change((now.per_day / prev.per_day - 1) * 100, "%", "MoM", True),
                 change((now.per_day / ago.per_day - 1) * 100, "%", "YoY", True))
    rate = card("Low-star rate", f"{now.rate:.1%}",
                change((now.rate - prev.rate) * 100, " pp", "MoM", False),
                change((now.rate - ago.rate) * 100, " pp", "YoY", False))
    # both cards in one box as tall as the chart on the right, with a gap between them
    st.markdown(f'<div style="height:{TOP_H}px;display:flex;flex-direction:column;gap:{GAP}px">'
                f'{daily}{rate}</div>', unsafe_allow_html=True)


def stacked(tot, month):
    m = tot.loc[shift(month, 5):month].reset_index()
    d = pd.concat([m.assign(kind="Low-star (1-2)", n=m.low_per_day, k=0),
                   m.assign(kind="3-5 stars", n=m.per_day - m.low_per_day, k=1)])
    x = alt.X("year_month:O", title=None, axis=alt.Axis(labelAngle=0))
    bars = alt.Chart(d).mark_bar().encode(
        x=x, y=alt.Y("n:Q", title=None, axis=alt.Axis(format="~s")),
        color=alt.Color("kind:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=["Low-star (1-2)", "3-5 stars"], range=[LOW, REST])),
        order=alt.Order("k:Q"),                                            # low-star at the bottom
        tooltip=["year_month", alt.Tooltip("per_day:Q", format=",.0f", title="Daily reviews"),
                 alt.Tooltip("low_per_day:Q", format=",.0f", title="Daily low-star"),
                 alt.Tooltip("rate:Q", format=".1%", title="Low-star rate")])
    total = alt.Chart(m).mark_text(dy=-8).encode(x=x, y="per_day:Q", text=alt.Text("per_day:Q", format=",.0f"))
    rate = alt.Chart(m.assign(mid=m.low_per_day / 2)).mark_text(color="white", fontWeight="bold").encode(
        x=x, y="mid:Q", text=alt.Text("rate:Q", format=".1%"))
    st.altair_chart((bars + total + rate).properties(height="container"), width="stretch", height=TOP_H)


def table(kpi, month):
    st.subheader(f"By category — {month}")
    cols = {"reviews_per_day": "Reviews / day", "reviews_per_day_mom_pct": "MoM", "reviews_per_day_yoy_pct": "YoY",
            "low_star_rate": "Low-star rate", "low_star_rate_mom_pp": "Rate MoM", "low_star_rate_yoy_pp": "Rate YoY"}
    t = (kpi[kpi.year_month == month].sort_values("reviews_per_day", ascending=False)
         .assign(low_star_rate=lambda d: d.low_star_rate * 100).set_index("category")[list(cols)].rename(columns=cols))
    pct, pp = (lambda v: f"{v:+.1f}%"), (lambda v: f"{v:+.2f} pp")
    st.dataframe(t.style.format({"Reviews / day": "{:,.0f}", "MoM": pct, "YoY": pct, "Low-star rate": "{:.1f}%",
                                 "Rate MoM": pp, "Rate YoY": pp}, na_rep="–")
                 .map(lambda v: f"color: {DOWN}" if v > 0 else f"color: {UP}" if v < 0 else "",
                      subset=["MoM", "YoY"])                       # more reviews = green
                 .map(lambda v: f"color: {UP}" if v > 0 else f"color: {DOWN}" if v < 0 else "",
                      subset=["Rate MoM", "Rate YoY"]))            # higher low-star rate = red


def shares(kpi, month):
    """Two 100% bars side by side, same height and width, categories in the same order on both."""
    m = kpi[kpi.year_month == month]
    stars = short(duck("q13").query("year_month == @month"))
    stars = stars.assign(kind=stars.rating.astype(str) + "★", n=stars.n_reviews, k=stars.rating)
    order = m.sort_values("low_star_rate", ascending=False).category.tolist()   # same rows on both charts
    t = short(duck("q11").query("year_month == @month"))
    t["share"] = t.n_low_1m / t.groupby("category").n_low_1m.transform("sum")
    t["k"] = t.tier.map({"good": 0, "mid": 1, "bad": 2})                     # stack good -> mid -> bad
    y = alt.Y("category:N", sort=order, title=None)
    x = alt.X("n:Q", stack="normalize", title=None, axis=alt.Axis(format="%"))

    def bars(d, color, tip):
        return alt.Chart(d).mark_bar().encode(
            y=y, x=x, color=color, order=alt.Order("k:Q"),
            tooltip=["category", alt.Tooltip(f"{tip}:N", title="Part"),
                     alt.Tooltip("share:Q", format=".1%", title="Share"),
                     alt.Tooltip("n:Q", format=",", title="Reviews")]).properties(height=320)

    left, right = st.columns(2)                       # one line of title each, so the two charts line up
    left.subheader(f"Review share by star rating — {month}")
    right.subheader(f"Low-star share by product tier — {month}", help=lines(
        "Tier: products ranked by their low-star rate over all their reviews against products of the same "
        "subcategory; lowest third = good, middle = mid, highest = bad.",
        "Only products with ≥ 100 reviews."))
    left.altair_chart(bars(stars, alt.Color("kind:N", scale=STARS, title=None, legend=LEGEND), "kind"),
                      width="stretch")
    right.altair_chart(bars(t.assign(n=t.n_low_1m), alt.Color("tier:N", scale=TIERS, title=None, legend=LEGEND),
                            "tier"), width="stretch")


def trend(kpi, month):
    st.subheader(f"Low-star rate and products in alert by category — last 6 months ({shift(month, 5)} to {month})", help=lines(
        "Low-star rate: low-star reviews / all reviews of the category in the month.",
        "Products in alert: products in alert / products judged that month.",
        "A product is in alert when its low-star rate over the 6 months up to this month is at least 10 points "
        "higher than over the 6 months before.",
        "Judged: products with ≥ 100 reviews in total, a review this month and ≥ 30 reviews in each of the two "
        "6-month windows.",
        "Point at a month to see every category."))
    d = (short(duck("q12")).merge(kpi[["category", "year_month", "low_star_rate", "low_star_rate_mom_pp"]],
                                  on=["category", "year_month"]).sort_values("year_month"))
    d["alert_mom_pp"] = d.groupby("category").alert_share.diff() * 100       # change vs the month before, points
    first = shift(month, 5)
    d = d.query("year_month >= @first and year_month <= @month")
    x = alt.X("year_month:O", title=None, axis=alt.Axis(labelAngle=0))

    def panel(y, mom, title):
        lo, hi = d[y].min() - 0.01, d[y].max() + 0.01               # axis: lowest value - 1 point to highest + 1 point
        lines = alt.Chart(d).mark_line(strokeWidth=2, point=True).encode(
            x=x, y=alt.Y(f"{y}:Q", title=title, axis=alt.Axis(format="%"), scale=alt.Scale(domain=[lo, hi])),
            color=alt.Color("category:N", scale=CAT, title=None, legend=alt.Legend(orient="top", columns=10)))
        # one row per month, one column per category: "19.1%  (-1.02 pp)", shown together when pointing at a month
        label = d.assign(text=d[y].map("{:.1%}".format) + "  (" + d[mom].map("{:+.2f} pp".format) + " MoM)")
        wide = label.pivot(index="year_month", columns="category", values="text").reset_index()
        near = alt.selection_point(name=f"near_{y}", fields=["year_month"], nearest=True, on="pointerover", empty=False)
        rule = alt.Chart(wide).mark_rule(color="#888").encode(
            x=x, opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
            tooltip=["year_month"] + [alt.Tooltip(f"{c}:N") for c in COLORS if c in wide]).add_params(near)
        return (lines + rule).properties(height=240)

    st.altair_chart(alt.vconcat(panel("low_star_rate", "low_star_rate_mom_pp", "Low-star rate"),
                                panel("alert_share", "alert_mom_pp", "Products in alert")), width="stretch")
