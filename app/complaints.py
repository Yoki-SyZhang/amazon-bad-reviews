# ⑦ Dashboard page "Category": in one category, what do low-star reviews complain about, and what is getting worse?
#
# Everything follows three pickers: category, month, window (1 month, or the 6 months up to the month).
#   Key numbers    q10 + q12  reviews, low-star rate, products in alert, vs the window before
#   Subcategories  q16        share of the window's low-star reviews per subcategory (pie), and low-star rate
#                             of the chosen subcategories over the 6 months up to the month (lines)
#   Complaints     q14        share of low-star reviews with each complaint; how many more the bad tier has
#   Brands         q17        the 10 brands with the highest low-star rate in the window
#   Attributes     q22        each value of one attribute: products, reviews, bad-tier and low-star share in the
#                             window, sorted by either share
#   Alerts         q15        the 10 products in alert with the largest rise in low-star reviews: 6-month rate
#                             lines, then a table of the same products (same order, same colors)
#   Appendix       q14        how the complaints were tagged and how well the model does (not tied to the pickers)
# Only Beauty and Health can be picked: the complaint tags and the review sample exist only for them.
import altair as alt
import pandas as pd
import streamlit as st

from data import duck
from overview import LATEST, change, lines, shift

TAGGED = {"Beauty_and_Personal_Care", "Health_and_Household"}
GAP = 16
PALETTE = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#ff9da7", "#9c755f",
           "#bab0ac", "#a0cbe8", "#ffbe7d", "#ff9d9a", "#86bcb6", "#8cd17d", "#f1ce63", "#d4a6c8", "#fabfd2",
           "#d7b5a6", "#79706e"]       # subcategory colors, given in alphabetical order (same on the pie and lines)
OTHERS = "All others"
TEN = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac"]
PARTLY = {"poor_value_price", "shipping_problem", "return_problem"}   # shared with the seller / carrier, or not the brand's
NO_CONCLUSION = {("Beauty_and_Personal_Care", "container_leak"), ("Health_and_Household", "inaccurate_reading")}
FIX = alt.Scale(domain=["Brand can fix", "Partly or not the brand's"], range=["#2b6cb0", "#b8b8b8"])
ALL = "All subcategories"
ATTRS = {"item_form": "Item form", "scent": "Scent", "material": "Material", "skin_type": "Skin type",
         "price_band": "Price band"}                                # q22 attribute -> name on the page
SORTS = {"bad_share": "bad-tier share", "low_share": "low-star share"}   # q22 column -> name on the page


def name(category):
    return category.replace("_", " ")                                  # Beauty_and_Personal_Care -> Beauty and ...


def render():
    kpi = duck("q10")
    cats = sorted(TAGGED)
    months = sorted(kpi.year_month[kpi.year_month >= "2018-01"].unique(), reverse=True)
    title = st.empty()                          # the title spans the page; it is filled in once the pickers are read
    note, c1, c2, c3 = st.columns([5, 3, 1.3, 1.3], vertical_alignment="bottom")   # pickers on the line below
    cat = c1.selectbox("Category", cats, format_func=name)
    month = c2.selectbox("Month", months, index=months.index(LATEST),
                         format_func=lambda m: f"{m} (incomplete data)" if m > LATEST else m)
    w = c3.selectbox("Window", [1, 6], format_func=lambda k: "1 month" if k == 1 else "6 months")
    head = f"Complaints — {name(cat)} | {month}" + (" | Last 6 months" if w == 6 else "")
    title.title(head)                                                  # same size as the overview's title
    note.markdown("Low-star = 1 or 2 stars.")
    if month > LATEST:
        st.warning("Reviews from 2023-04 on were not all collected. Compare these months with care.")
    span = month if w == 1 else f"{shift(month, 5)} to {month}"         # the caliber at the end of every title
    key_numbers(kpi[kpi.category == cat], duck("q12").query("category == @cat").set_index("year_month"),
                month, w, span)
    subcategories(duck("q16").query("category == @cat"), cat, month, w, span)
    complaints(duck("q14").query("category == @cat"), cat, month, w, span)
    brands(duck("q17").query("category == @cat and year_month == @month and months == @w"), cat, w, span)
    attributes(duck("q22").query("category == @cat"), cat, month, w, span)
    q15 = duck("q15").query("category == @cat")
    top = alert_products(q15, month, w, span)
    if not top.empty:
        alert_table(top, q15, month, w, span, cat)
    appendix(duck("q14"))


def card(label, value, delta):
    """HTML of one card: label on top, then the number with its change to the right."""
    return (f'<div style="flex:1;border:1px solid rgba(128,128,128,.3);border-radius:8px;padding:10px 14px">'
            f'<div style="font-size:.85rem;opacity:.7">{label}</div>'
            f'<div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap">'
            f'<span style="font-size:1.8rem;font-weight:600">{value}</span>'
            f'<span style="font-size:.78rem">{delta}</span></div></div>')


def window(kpi, end, w):
    """Reviews, reviews per day and low-star rate over the w months ending at `end`."""
    d = kpi[kpi.year_month.isin([shift(end, k) for k in range(w)])]
    n, low, days = d.n_reviews.sum(), d.n_low.sum(), d.days.sum()
    return n, (n / days if days else float("nan")), (low / n if n else float("nan"))


def key_numbers(kpi, alerts, month, w, span):
    before = shift(month, w)                                           # the window before ends here
    period = "MoM" if w == 1 else "vs 6 months before"
    st.subheader(f"Key numbers — {span}", help=lines(
        "Reviews: all reviews of the category in the window.",
        "Low-star rate: low-star reviews / all reviews.",
        "Products in alert: products whose low-star rate over the 6 months up to the month is at least 10 points "
        "higher than over the 6 months before; with 6 months, a product in alert in any of the months counts once.",
        "Changes compare with the month before (1 month) or the 6 months before (6 months); reviews are compared "
        "per day, as months have different lengths."))
    n, per_day, rate = window(kpi, month, w)
    _, per_day0, rate0 = window(kpi, before, w)
    col = "products_alert" if w == 1 else "products_alert_6m"
    a = alerts[col].get(month, 0)
    a0 = alerts[col].get(before, float("nan"))

    def tag(v, unit, good_if_up):
        return "" if pd.isna(v) else change(v, unit, period, good_if_up)

    boxes = [card("Reviews", f"{n:,.0f}", tag((per_day / per_day0 - 1) * 100, "%", True)),
             card("Low-star rate", f"{rate:.1%}", tag((rate - rate0) * 100, " pp", False)),
             card("Products in alert", f"{a:,.0f}", tag((a / a0 - 1) * 100, "%", False))]
    st.markdown(f'<div style="display:flex;gap:{GAP}px">{"".join(boxes)}</div>', unsafe_allow_html=True)


def subcategories(sub, cat, month, w, span):
    """Left: pie of the window's low-star reviews by subcategory. Right: low-star rate of the chosen subcategories."""
    names = sorted(sub.subcat.unique())
    colors = alt.Scale(domain=names + [OTHERS], range=[PALETTE[i % len(PALETTE)] for i in range(len(names))] + ["#d0d0d0"])
    axis = [shift(month, k) for k in range(5, -1, -1)]
    pts = []
    for m in axis:                                     # each point adds up the w months ending at m
        d = sub[sub.year_month.isin([shift(m, k) for k in range(w)])].groupby("subcat")[["n_reviews", "n_low"]].sum()
        pts.append(d.assign(year_month=m).reset_index())
    d = pd.concat(pts)
    d["rate"] = d.n_low / d.n_reviews
    now = d[d.year_month == month].sort_values("n_low", ascending=False)

    t1, t2, t3 = st.columns([1, 1.25, 0.75], vertical_alignment="bottom")   # titles in one row, so they line up
    t1.subheader(f"Low-star share by subcategory — {span}", help=lines(
        "Share of the category's low-star reviews in the window that come from each subcategory.",
        "The 9 largest have their own slice; the rest are added up in All others.",
        "Subcategories with fewer than 30 products are pooled into one.",
        "Only products with ≥ 100 reviews."))
    t2.subheader(f"Low-star rate by subcategory — {axis[0]} to {month}", help=lines(
        "Each point: low-star reviews / all reviews of the subcategory in that month." if w == 1 else
        "Each point: low-star reviews / all reviews of the subcategory in the 6 months up to that month.",
        "Choose the subcategories on the right; the 6 with the most reviews are chosen at first.",
        "Only products with ≥ 100 reviews.",
        "Point at a line to see its numbers."))
    chosen = t3.multiselect("Subcategories", names, default=sorted(now.nlargest(6, "n_reviews").subcat),
                            key=f"subcats_{cat}", label_visibility="collapsed")
    c1, c2 = st.columns([1, 2])

    pie = now.assign(slice=now.subcat.where(now.subcat.isin(now.subcat.head(9)), OTHERS))
    pie = pie.groupby("slice", as_index=False).n_low.sum()
    pie["share"] = pie.n_low / pie.n_low.sum()
    pie["k"] = pie.n_low.where(pie.slice != OTHERS, -1)                  # largest first, All others last
    c1.altair_chart(alt.Chart(pie).mark_arc().encode(
        theta=alt.Theta("n_low:Q", stack=True), order=alt.Order("k:Q", sort="descending"),
        color=alt.Color("slice:N", scale=colors, title=None,                 # legend: only the slices, largest first
                        legend=alt.Legend(orient="right", labelLimit=170,
                                          values=pie.sort_values("k", ascending=False).slice.tolist())),
        tooltip=[alt.Tooltip("slice:N", title="Subcategory"), alt.Tooltip("n_low:Q", format=",", title="Low-star reviews"),
                 alt.Tooltip("share:Q", format=".1%", title="Share")]).properties(height=320), width="stretch")

    d = d[d.subcat.isin(chosen)]
    if d.empty:
        c2.info("Choose at least one subcategory.")
        return
    lo, hi = d.rate.min() - 0.01, d.rate.max() + 0.01               # axis fits the chosen lines
    hover = alt.selection_point(name="sub_hover", fields=["subcat"], on="pointerover", nearest=True, empty=False)
    base = alt.Chart(d).encode(
        x=alt.X("year_month:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("rate:Q", title=None, axis=alt.Axis(format="%"), scale=alt.Scale(domain=[lo, hi])),
        color=alt.Color("subcat:N", scale=colors, title=None, legend=alt.Legend(orient="top", columns=4, labelLimit=220, values=chosen)))
    line = base.mark_line(point=True).encode(strokeWidth=alt.condition(hover, alt.value(4), alt.value(2)))
    targets = base.mark_point(size=200, opacity=0).encode(          # invisible, larger points: easy to point at
        tooltip=[alt.Tooltip("subcat:N", title="Subcategory"), alt.Tooltip("year_month:N", title="Month"),
                 alt.Tooltip("rate:Q", format=".1%", title="Low-star rate"),
                 alt.Tooltip("n_reviews:Q", format=",", title="Reviews")]).add_params(hover)
    c2.altair_chart((line + targets).properties(height=320), width="stretch")


def complaints(tags, cat, month, w, span):
    """Left: share of low-star reviews with each complaint. Right: extra complaints per 100 reviews, bad vs good tier."""
    d = tags[tags.year_month.isin([shift(month, k) for k in range(w)])]
    d = d[[(cat, t) not in NO_CONCLUSION for t in d.tag]]
    once = d.drop_duplicates(["year_month", "tier"])                    # n_low / n_reviews: once per month x tier
    per = d.groupby(["tag", "tier"]).n_tag.sum().unstack()
    rev = once.groupby("tier").n_reviews.sum()
    t = pd.DataFrame({"n": per.sum(axis=1)})
    t["share"] = t.n / once.n_low.sum()
    t["excess"] = 100 * (per["bad"] / rev["bad"] - per["good"] / rev["good"])
    m = d.drop_duplicates("tag").set_index("tag")
    t["adjusted"] = t.excess * m.precision / m.recall
    t["f1"] = m.f1
    t = t.reset_index()
    t["label"] = t.tag.str.replace("_", " ").str.capitalize()           # not_effective -> Not effective
    t["fix"] = t.tag.map(lambda g: "Partly or not the brand's" if g in PARTLY else "Brand can fix")

    def bars(x, fmt, axis_fmt, title):
        tip = [alt.Tooltip("label:N", title="Complaint"), alt.Tooltip(f"{x}:Q", format=fmt, title=title),
               alt.Tooltip("fix:N", title="Fixable")]
        if x == "excess":
            tip += [alt.Tooltip("adjusted:Q", format=".2f", title="Corrected for model errors"),
                    alt.Tooltip("f1:Q", format=".2f", title="Model F1")]
        order = t.sort_values(x, ascending=False).label.tolist()        # largest on top (sort="-x" fails in a layer)
        base = alt.Chart(t).encode(y=alt.Y("label:N", sort=order, title=None),
                                   x=alt.X(f"{x}:Q", title=None, axis=alt.Axis(format=axis_fmt)))
        bar = base.mark_bar().encode(color=alt.Color("fix:N", scale=FIX, title=None, legend=alt.Legend(orient="top")),
                                     tooltip=tip)
        text = base.mark_text(align="left", dx=3).encode(text=alt.Text(f"{x}:Q", format=fmt))
        return (bar + text).properties(height=34 * len(t))

    left, right = st.columns(2)
    left.subheader(f"Complaints in low-star reviews — {span}", help=lines(
        "Share of the category's low-star reviews that make each complaint (all products).",
        "One review can make several complaints, so the shares add up to more than 100%."))
    right.subheader(f"Extra complaints of bad-tier products — {span}", help=lines(
        "Extra = 100 × (bad-tier low-star reviews with the complaint ÷ all bad-tier reviews) − 100 × (good-tier "
        "low-star reviews with the complaint ÷ all good-tier reviews).",
        "Tier: products with ≥ 100 reviews ranked by low-star rate within their subcategory; lowest third = good, "
        "highest third = bad.",
        "Point at a bar for the number corrected for the model's tagging errors."))
    left.altair_chart(bars("share", ".1%", ".0%", "Share of low-star reviews"), width="stretch")
    right.altair_chart(bars("excess", ".2f", ".0f", "Extra per 100 reviews"), width="stretch")


def alert_top(q15, month, w):
    """The 10 products in alert with the largest rise in low-star reviews in the window, largest first (also used by
    the product page, so both pages list the same products)."""
    window = [shift(month, k) for k in range(w)]
    ranked = q15[q15.year_month.isin(window) & q15["rank"].notna()]
    top = ranked.loc[ranked.groupby("parent_asin").extra_low.idxmax()]    # each product at its largest month
    top = top.nlargest(10, "extra_low").reset_index(drop=True)
    top["pos"] = range(1, len(top) + 1)
    return top


def alert_products(q15, month, w, span):
    """Lines of the low-star rate of the 10 products in alert with the largest rise in low-star reviews: each point
    is the rate in that month (1 month) or over the 6 months up to it (6 months), so the table below can be read
    off the chart. Returns those 10 products in the legend's order."""
    top = alert_top(q15, month, w)
    st.subheader(f"Products with the largest rise in low-star reviews (in alert) — {span}" +
                 (" (last 6 months average)" if w == 6 else ""), help=lines(
        "Rise in low-star reviews = (low-star rate over the last 6 months − over the 6 months before) × reviews in "
        "the last 6 months.",
        "In alert: low-star rate over the 6 months up to the month at least 10 points higher than over the 6 months "
        "before (both with ≥ 30 reviews; products with ≥ 100 reviews).",
        ("Each point: the product's low-star rate in that month." if w == 1 else
         "Each point: the product's low-star rate over the 6 months up to that month."),
        "Right of the dashed line: the last 6 months.",
        "Click a product in the legend to pick out its line."))
    if top.empty:
        st.info("No product is in alert in this window.")
        return top
    months = [shift(month, k) for k in range(11, -1, -1)]
    d = q15[q15.parent_asin.isin(top.parent_asin) & q15.year_month.isin(months)].merge(
        top[["parent_asin", "pos"]], on="parent_asin")
    d["product"] = d.title.str.slice(0, 40)
    d["y"] = d.low_1m / d.n_1m if w == 1 else d.rate_6m                 # same window as the table below
    d["n"] = d.n_1m if w == 1 else d.n_6m
    order = d[d.year_month == d.groupby("parent_asin").year_month.transform("max")].sort_values(
        "y", ascending=False)["product"].tolist()                       # legend top to bottom = line ends
    lo, hi = d.y.min() - 0.01, d.y.max() + 0.01
    per = "month" if w == 1 else "6 months"
    pick = alt.selection_point(name="alert_pick", fields=["product"], bind="legend")
    hover = alt.selection_point(name="alert_hover", fields=["product"], on="pointerover", nearest=True, empty=False)
    x = alt.X("year_month:O", title=None, axis=alt.Axis(labelAngle=0), scale=alt.Scale(domain=months))
    line = alt.Chart(d).mark_line(point=True).encode(
        x=x, y=alt.Y("y:Q", title=None, axis=alt.Axis(format="%"), scale=alt.Scale(domain=[lo, hi])),
        color=alt.Color("product:N", title=None, sort=order, scale=alt.Scale(domain=order, range=TEN[:len(order)]),
                        legend=alt.Legend(orient="right", labelLimit=320)),
        opacity=alt.condition(pick, alt.value(1), alt.value(0.15)),
        strokeWidth=alt.condition(hover, alt.value(4), alt.value(2)),
        tooltip=[alt.Tooltip("title:N", title="Product"), alt.Tooltip("year_month:N", title="Month"),
                 alt.Tooltip("y:Q", format=".1%", title=f"Low-star rate, {per}"),
                 alt.Tooltip("n:Q", format=",", title=f"Reviews, {per}")]).add_params(pick, hover)
    cut = alt.Chart(pd.DataFrame({"year_month": [shift(month, 6)]})).mark_rule(strokeDash=[4, 4], color="#888").encode(x=x)
    st.altair_chart((cut + line).properties(height=380), width="stretch")
    top["product"] = top.title.str.slice(0, 40)
    return top.set_index("product").loc[order].reset_index()            # the legend's order


def top3(counts, n_low):
    """The 3 most common complaints and their share of the low-star reviews: "Not effective 74% · Hard to use 20% · ..."."""
    counts = pd.to_numeric(counts, errors="coerce").dropna()          # a row from iterrows() is of mixed type
    if counts.empty or not n_low:
        return "–"
    return " · ".join(f"{t.replace('_', ' ').capitalize()} {v / n_low:.0%}" for t, v in counts.nlargest(3).items() if v)


def alert_table(top, q15, month, w, span, cat):
    """The products of the chart above, one row each, in the legend's order: low-star rate in the window, its change
    against the same window 6 months earlier, and the 3 most common complaints in the window."""
    tags = [c for c in q15.columns[q15.columns.get_loc("n_tagged") + 1:] if (cat, c) not in NO_CONCLUSION]

    def window(end):                                   # per product: everything added up over the w months to end
        return q15[q15.year_month.isin([shift(end, k) for k in range(w)])].groupby("parent_asin")[
            ["n_1m", "low_1m"] + tags].sum(min_count=1)
    now, before = window(month), window(shift(month, 6))
    rate, rate0 = now.low_1m / now.n_1m, before.low_1m / before.n_1m

    p = top.parent_asin
    col_rate = "Low-star rate" if w == 1 else "Low-star rate (average)"
    col_pop = "Period over period (vs 6 months before)"
    st.subheader(f"Products in the chart above — {span}", help=lines(
        "Low-star rate: in the month (the last point of the line above)." if w == 1 else
        "Low-star rate (average): low-star reviews / all reviews over the 6 months (the last point of the line above).",
        "Period over period: change in percentage points against " +
        ("the same month 6 months earlier" if w == 1 else "the 6 months before") + " (the point at the dashed line).",
        "Top 3 complaints: the most common complaints in the product's low-star reviews in the " +
        ("month" if w == 1 else "6 months") + ", with their share of them."))
    t = pd.DataFrame({
        "Product": top.title, "Brand": top.brand.fillna("–"), "Subcategory": top.subcat,
        col_rate: rate.reindex(p).values, col_pop: (rate.reindex(p) - rate0.reindex(p)).values * 100,
        "Reviews": now.n_1m.reindex(p).values,
        "Top 3 complaints": [top3(now.loc[x, tags], now.loc[x, "low_1m"]) if x in now.index else "–" for x in p]})
    color = lambda v: "" if pd.isna(v) else f"color: {'#d62728' if v > 0 else '#2ca02c'}"   # worse = red
    st.dataframe(t.style.format({col_rate: "{:.1%}", col_pop: "{:+.1f} pp", "Reviews": "{:,.0f}"}, na_rep="–")
                 .map(color, subset=[col_pop]), hide_index=True, width="stretch")


def attributes(q22, cat, month, w, span):
    """Each value of one attribute (columns, worst first) with its products, reviews, low-star and bad-tier share."""
    subs = [ALL] + sorted(s for s in q22.subcat.unique() if s != ALL)   # from all months: the list stays the same
    q22 = q22[(q22.year_month == month) & (q22.months == w)]
    whole = q22[(q22.subcat == ALL) & (q22.filled >= 0.1)]          # attributes filled in for >= 10% of products
    attrs = [a for a in ATTRS if a in set(whole.attribute)]
    t1, t2, t3, t4 = st.columns([2.2, 1, 1, 1], vertical_alignment="bottom")
    t1.subheader(f"Product attributes — {span}", help=lines(
        "Products with ≥ 100 reviews that have a review in the " + ("month." if w == 1 else "6 months.") +
        " Reviews and low-star share add up their reviews in that window.",
        "Each column is one value of the attribute as sellers filled it in. Values with fewer than 30 products and "
        "products with no value are left out. The attributes offered are those filled in for ≥ 10% of the "
        "category's products.",
        "Bad-tier share counts products: of the products with this value, the share in the bad tier (the third with "
        "the highest low-star rate in their subcategory). Each product counts once, and 33% is normal. The tier comes "
        "from all of a product's reviews: one month has a median of 4 reviews per product, too few to rank again.",
        "Low-star share counts reviews: low-star reviews / all reviews of these products together, so a product with "
        "many reviews weighs more. So it can rank the values differently.",
        "Sort by either share with the picker on the right; the 30 highest are shown.",
        "These are associations, not causes: products with one value also differ in other ways."))
    sub = t2.selectbox("Subcategory", subs, key=f"attr_sub_{cat}", label_visibility="collapsed")
    attr = t3.selectbox("Attribute", attrs, format_func=ATTRS.get, key=f"attr_{cat}", label_visibility="collapsed")
    by = t4.selectbox("Sort by", list(SORTS), format_func=lambda k: "Sort by " + SORTS[k], key=f"attr_sort_{cat}",
                      label_visibility="collapsed")
    d = q22[(q22.subcat == sub) & (q22.attribute == attr)].sort_values([by, "n_products"], ascending=False)
    if d.empty:
        st.info(f"No {ATTRS[attr].lower()} value has 30 or more products with reviews in this subcategory and "
                f"window.")
        return
    top = d.head(30)
    rows = {"Products": top.n_products, "Reviews": top.n_reviews,
            "Bad-tier share (products)": top.bad_share, "Low-star share (reviews)": top.low_share}
    t = pd.DataFrame({k: v.values for k, v in rows.items()}, index=top.value).T     # one column per value
    fmt = {"Products": "{:,.0f}", "Reviews": "{:,.0f}",
           "Bad-tier share (products)": "{:.1%}", "Low-star share (reviews)": "{:.1%}"}
    style = t.style
    for row, f in fmt.items():                                       # each row has its own number format
        style = style.format(f, subset=pd.IndexSlice[[row], :])
    st.dataframe(style, width="stretch")                             # wider than the page: scrolls inside the table
    st.caption(f"{len(d)} values with ≥ 30 products" + (f", the 30 with the highest {SORTS[by]} shown" if len(d) > 30
               else "") + f". {1 - d.filled.iloc[0]:.0%} of the products here have no {ATTRS[attr].lower()}.")


def brands(q17, cat, w, span):
    """The 10 brands of the category with the highest low-star rate in the window."""
    col_rate = "Low-star rate" if w == 1 else "Low-star rate (average)"
    col_pop = "Period over period (vs 6 months before)"
    st.subheader(f"Brands with the highest low-star rate — {span}" + (" (last 6 months average)" if w == 6 else ""),
                 help=lines(
        "Brands with ≥ 3 products of ≥ 100 reviews and ≥ " + ("100 reviews in the month." if w == 1 else
                                                              "600 reviews in the 6 months."),
        "Period over period: change in percentage points against " +
        ("the same month 6 months earlier" if w == 1 else "the 6 months before") +
        "; – when that period has too few reviews.",
        "Top 3 complaints: the most common complaints in the brand's low-star reviews in the " +
        ("month" if w == 1 else "6 months") + ", with their share of them."))
    if q17.empty:
        st.info("No brand has enough reviews in this window.")
        return
    q17 = q17.sort_values("rank")
    tags = [c for c in q17.columns[q17.columns.get_loc("diff_low") + 1:] if (cat, c) not in NO_CONCLUSION]
    t = pd.DataFrame({
        "Brand": q17.brand, "Products": q17.n_products, col_rate: q17.rate, col_pop: q17.change * 100,
        "Reviews": q17.n_reviews, "Top 3 complaints": [top3(r[tags], r.n_low) for _, r in q17.iterrows()]})
    color = lambda v: "" if pd.isna(v) else f"color: {'#d62728' if v > 0 else '#2ca02c'}"   # worse = red
    st.dataframe(t.style.format({col_rate: "{:.1%}", col_pop: "{:+.1f} pp", "Reviews": "{:,.0f}"}, na_rep="–")
                 .map(color, subset=[col_pop]), hide_index=True, width="stretch")


def appendix(q14):
    """Collapsed at the bottom: how complaints were tagged, and the model's F1 per complaint in both categories."""
    total = q14.drop_duplicates(["category", "year_month", "tier"]).n_low.sum()
    with st.expander("Appendix: how complaints are tagged"):
        st.markdown(lines(
            "DeepSeek, a large language model, tagged 10,461 low-star reviews with written definitions of each "
            "complaint; a word-based model (TF-IDF + logistic regression, in Spark) learned from them and tagged all "
            f"{total / 1e6:.2f} million low-star reviews of Beauty and Health.",
            "F1: how closely the model agrees with DeepSeek on 300 test reviews per category (1 = always).",
            "F1 ≥ 0.7: use the number as it is; below 0.7: trust the direction, not the exact size.",
            "Not shown in the charts: container leak in Beauty (F1 0.29) and inaccurate reading in Health (only 2 test "
            "reviews had it, too few to judge)."))
        for col, cat in zip(st.columns(2), sorted(TAGGED)):
            m = q14[q14.category == cat].drop_duplicates("tag").sort_values("f1", ascending=False)
            use = ["Not shown" if (cat, t) in NO_CONCLUSION else "Direct" if f >= 0.7 else "Direction only"
                   for t, f in zip(m.tag, m.f1)]
            col.markdown(f"**{name(cat)}**")
            col.dataframe(pd.DataFrame({"Complaint": m.tag.str.replace("_", " ").str.capitalize(), "F1": m.f1,
                                        "Use": use}),
                          column_config={"F1": st.column_config.ProgressColumn(format="%.2f", min_value=0, max_value=1)},
                          hide_index=True, width="stretch")
