# ⑦ Dashboard page "Product": why does one product get low-star reviews?
#
# Pickers: category, subcategory, month, window (1 month, or the 6 months up to the month), then the product: the
# products in alert in the window (the same 10 as the category page) and the products whose reviews are in Atlas.
#   Product info  q21              full name, brand, store, subcategory, price, rating, review dates, attributes
#   Key numbers   q18 + q16 + q21  reviews, low-star rate, its subcategory's rate, tier, alert
#   Trend         q18 + q16        low-star rate month by month next to the subcategory's, and reviews per month
#   Complaints    q18 + q19        share of the product's low-star reviews with each complaint, next to its subcategory
#   Reviews       q20 (Atlas)      the most helpful low-star reviews, overall or for one complaint (the sample only)
# Only Beauty and Health can be picked: the complaint tags and review texts exist only for them.
import html

import altair as alt
import pandas as pd
import streamlit as st

from complaints import FIX, GAP, NO_CONCLUSION, PARTLY, TAGGED, alert_top, card, name
from data import duck, mongo
from overview import LATEST, change, lines, shift

MONTHS = 24                    # months drawn in the trend


def render():
    kpi = duck("q10")
    cats = sorted(TAGGED)
    months = sorted(kpi.year_month[kpi.year_month >= "2018-01"].unique(), reverse=True)
    title = st.empty()
    note, c1, c2, c3, c4 = st.columns([2.2, 2.6, 2.6, 1.3, 1.3], vertical_alignment="bottom")
    cat = c1.selectbox("Category", cats, format_func=name)
    month = c3.selectbox("Month", months, index=months.index(LATEST),
                         format_func=lambda m: f"{m} (incomplete data)" if m > LATEST else m, key="product_month")
    w = c4.selectbox("Window", [1, 6], format_func=lambda k: "1 month" if k == 1 else "6 months", key="product_window")
    products = duck("q21").query("category == @cat")
    alert = alert_top(duck("q15").query("category == @cat"), month, w).parent_asin.tolist()   # largest rise first
    products = products[products.in_sample | products.parent_asin.isin(alert)]
    if products.empty:
        title.title(f"Product — {name(cat)} | {month}")
        st.info("No product of this category is in alert in this window, and none is in the review sample.")
        return
    subs = sorted(products.subcat.unique())
    first = products.set_index("parent_asin").subcat.get(alert[0]) if alert else None      # where the worst alert is
    sub = c2.selectbox("Subcategory", subs, index=subs.index(first) if first in subs else 0,
                       key=f"sub_{cat}_{month}_{w}")
    asin, p = pick_product(products, alert, cat, sub)

    head = f"Product — {p.title[:60]} | {month}" + (" | Last 6 months" if w == 6 else "")
    title.title(head)
    note.markdown("Low-star = 1 or 2 stars.")
    product_card(p, asin)
    if month > LATEST:
        st.warning("Reviews from 2023-04 on were not all collected. Compare these months with care.")
    span = month if w == 1 else f"{shift(month, 5)} to {month}"
    q18 = duck("q18", category=cat, asin=asin).set_index("year_month")
    q16 = duck("q16").query("category == @cat and subcat == @p.subcat").set_index("year_month")
    key_numbers(q18, q16, p, month, w, span)
    trend(q18, q16, month, w)
    complaints(q18, duck("q19").query("category == @cat and subcat == @p.subcat").set_index("year_month"),
               cat, month, w, span)
    reviews(mongo("q20", asin=asin), cat, asin)


def product_card(p, asin):
    """What the product is: full name, brand, store, price, rating, review dates and the seller's attributes."""
    def item(label, value):
        return (f'<div><div style="font-size:.8rem;opacity:.65">{label}</div>'
                f'<div style="font-weight:600">{html.escape(str(value))}</div></div>')
    facts = [item("Brand", p.brand or "Not given")]
    if p.store and p.store != p.brand:                          # the seller's store, when it is not the brand
        facts.append(item("Store", p.store))
    facts += [item("Subcategory", p.subcat),
              item("Price", f"${p.price:,.2f}" if pd.notna(p.price) else "Not listed"),
              item("Average rating", f"{p.avg_rating:.2f} ★ ({p.n_reviews:,} reviews)"),
              item("Reviewed", f"{p.first_review} to {p.last_review}"),
              item("ASIN", asin)]
    attrs = [(name, p[col]) for col, name in [("item_form", "Item form"), ("scent", "Scent"),
                                              ("material", "Material"), ("skin_type", "Skin type")]
             if pd.notna(p[col]) and str(p[col]).strip()]
    tags = "".join(f'<span style="border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:2px 10px;'
                   f'font-size:.85rem">{n}: <b>{html.escape(str(v))}</b></span>' for n, v in attrs)
    st.markdown(
        f'<div style="border:1px solid rgba(128,128,128,.3);border-radius:8px;padding:12px 16px">'
        f'<div style="font-size:.8rem;opacity:.65">Product information</div>'
        f'<div style="font-size:1.15rem;font-weight:600;margin:2px 0 10px">{html.escape(p.title or "")}</div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px {GAP}px">'
        f'{"".join(facts)}</div>'
        f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:12px;align-items:center">'
        f'<span style="font-size:.8rem;opacity:.65">Attributes</span>'
        f'{tags or "<span style=font-size:.85rem>Not filled in by the seller</span>"}</div></div>',
        unsafe_allow_html=True)
    st.write("")                                                # a little space before the key numbers


def pick_product(products, alert, cat, sub):
    """Product picker (type in it to filter by name or ASIN): products in alert first (largest rise first), then by
    number of reviews."""
    d = products[products.subcat == sub]
    d = d.assign(k=d.parent_asin.map({a: i for i, a in enumerate(alert)})).sort_values(
        ["k", "n_reviews"], ascending=[True, False], na_position="last")
    label = {r.parent_asin: f"{r.title[:90]}  ({r.n_reviews:,} reviews, {r.parent_asin})" +
             ("  (in alert)" if r.parent_asin in alert else "") for r in d.itertuples()}
    asin = st.selectbox("Product", list(label), format_func=label.get, key=f"product_{cat}_{sub}",
                        help=lines("Type to filter by name or ASIN.",
                                   "Two kinds of products are listed:",
                                   "in alert: the 10 products with the largest rise in low-star reviews in the window, "
                                   "as on the Category page (listed first);",
                                   "review sample: products whose review texts are in Atlas (Beauty and Health, "
                                   "5,100 each)."))
    return asin, d.set_index("parent_asin").loc[asin]


def ratio(a, b):
    """a / b, or NaN when b is 0 or missing (a window without reviews)."""
    return a / b if pd.notna(b) and b else float("nan")


def total(df, end, w, cols):
    """Columns added up over the w months ending at `end` (missing months count as nothing)."""
    return df.reindex([shift(end, k) for k in range(w)])[cols].sum(min_count=1)


def pair(a, b):
    """HTML of one card holding two numbers side by side, split by a vertical line: (label, value, change) each."""
    half = lambda label, value, delta, line: (
        f'<div style="flex:1;padding:0 14px;{"border-left:1px solid rgba(128,128,128,.45)" if line else ""}">'
        f'<div style="font-size:.85rem;opacity:.7">{label}</div>'
        f'<div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap">'
        f'<span style="font-size:1.8rem;font-weight:600">{value}</span>'
        f'<span style="font-size:.78rem">{delta}</span></div></div>')
    return (f'<div style="flex:2;display:flex;border:1px solid rgba(128,128,128,.3);border-radius:8px;padding:10px 0">'
            f'{half(*a, False)}{half(*b, True)}</div>')


def key_numbers(q18, q16, p, month, w, span):
    period = "vs 6 months before"
    st.subheader(f"Key numbers — {span}", help=lines(
        "Changes compare with " + ("the same month 6 months earlier." if w == 1 else "the 6 months before."),
        "Subcategory: all products of the subcategory with ≥ 100 reviews.",
        "Tier: the product's low-star rate over all its reviews against its subcategory; lowest third = good, "
        "highest third = bad.",
        "In alert: low-star rate over the 6 months up to the month at least 10 points higher than over the 6 months "
        "before (both with ≥ 30 reviews)."))
    now, before = total(q18, month, w, ["n_reviews", "n_low"]), total(q18, shift(month, 6), w, ["n_reviews", "n_low"])
    s_now, s_before = total(q16, month, w, ["n_reviews", "n_low"]), total(q16, shift(month, 6), w, ["n_reviews", "n_low"])
    rate, rate0 = ratio(now.n_low, now.n_reviews), ratio(before.n_low, before.n_reviews)
    srate, srate0 = ratio(s_now.n_low, s_now.n_reviews), ratio(s_before.n_low, s_before.n_reviews)
    alerts = q18.in_alert.reindex([shift(month, k) for k in range(w)]).fillna(False)
    alert = ("Yes" if alerts.iloc[0] else "No") if w == 1 else f"{int(alerts.sum())} of 6 months"

    def tag(v, unit, good_if_up):
        return "" if pd.isna(v) else change(v, unit, period, good_if_up)

    fmt = lambda v: "–" if pd.isna(v) else f"{v:.1%}"
    boxes = [card("Reviews", f"{now.n_reviews:,.0f}" if pd.notna(now.n_reviews) else "0",
                  tag((ratio(now.n_reviews, before.n_reviews) - 1) * 100, "%", True)),
             pair(("Low-star rate", fmt(rate), tag((rate - rate0) * 100, " pp", False)),
                  ("Subcategory low-star rate", fmt(srate), tag((srate - srate0) * 100, " pp", False))),
             card("Tier", str(p.tier).capitalize(), ""),
             card("In alert", alert, "")]
    st.markdown(f'<div style="display:flex;gap:{GAP}px">{"".join(boxes)}</div>', unsafe_allow_html=True)


def trend(q18, q16, month, w):
    """Top: the product's low-star rate next to its subcategory's, months in alert shaded. Bottom: reviews per month."""
    axis = [shift(month, k) for k in range(MONTHS - 1, -1, -1)]
    rows = []
    for m in axis:
        pr, sr = total(q18, m, w, ["n_reviews", "n_low"]), total(q16, m, w, ["n_reviews", "n_low"])
        rows += [{"year_month": m, "line": "This product", "rate": ratio(pr.n_low, pr.n_reviews),
                  "n": pr.n_reviews},
                 {"year_month": m, "line": "Subcategory", "rate": ratio(sr.n_low, sr.n_reviews),
                  "n": sr.n_reviews}]
    d = pd.DataFrame(rows).dropna(subset=["rate"])
    per = "month" if w == 1 else "6 months up to the month"
    st.subheader(f"Low-star rate and reviews — {axis[0]} to {month}", help=lines(
        f"Each point: low-star reviews / all reviews in the {per}.",
        "Shaded: months the product was in alert.",
        "Dashed line: 6 months before the chosen month.",
        "Bars: the product's reviews in each month."))
    if d.empty:
        st.info("The product has no reviews in these months.")
        return
    x = alt.X("year_month:O", title=None, scale=alt.Scale(domain=axis), axis=alt.Axis(labelAngle=-45))
    y_extent = alt.Axis(format="%", minExtent=55)
    shade = q18.in_alert.reindex(axis).fillna(False)
    shade = pd.DataFrame({"year_month": shade[shade].index, "label": "In alert"})
    lo, hi = max(d.rate.min() - 0.01, 0), d.rate.max() + 0.01
    band = alt.Chart(shade).mark_rect(opacity=0.35).encode(
        x=x, color=alt.Color("label:N", title=None, scale=alt.Scale(domain=["In alert"], range=["#f4b6b0"])))
    line = alt.Chart(d).mark_line(point=True).encode(
        x=x, y=alt.Y("rate:Q", title=None, axis=y_extent, scale=alt.Scale(domain=[lo, hi])),
        color=alt.Color("line:N", title=None, scale=alt.Scale(domain=["This product", "Subcategory"],
                                                              range=["#c5221f", "#888888"]),
                        legend=alt.Legend(orient="top")),
        strokeDash=alt.StrokeDash("line:N", scale=alt.Scale(domain=["This product", "Subcategory"],
                                                            range=[[1, 0], [5, 4]]), legend=None),
        tooltip=[alt.Tooltip("line:N", title="Line"), alt.Tooltip("year_month:N", title="Month"),
                 alt.Tooltip("rate:Q", format=".1%", title=f"Low-star rate, {'month' if w == 1 else '6 months'}"),
                 alt.Tooltip("n:Q", format=",", title="Reviews")])
    cut = alt.Chart(pd.DataFrame({"year_month": [shift(month, 6)]})).mark_rule(strokeDash=[4, 4], color="#888").encode(x=x)
    top = alt.layer(band, cut, line).resolve_scale(color="independent").properties(height=280)
    st.altair_chart(top, width="stretch")
    bars = q18.reindex(axis).fillna({"n_reviews": 0}).reset_index()
    st.altair_chart(alt.Chart(bars).mark_bar(color="#9db4cf").encode(
        x=x, y=alt.Y("n_reviews:Q", title="Reviews", axis=alt.Axis(format=",", minExtent=55, tickCount=3)),
        tooltip=[alt.Tooltip("year_month:N", title="Month"), alt.Tooltip("n_reviews:Q", format=",", title="Reviews"),
                 alt.Tooltip("n_low:Q", format=",", title="Low-star reviews")]).properties(height=110), width="stretch")


def complaints(q18, q19, cat, month, w, span):
    """Bars: share of the product's low-star reviews with each complaint; tick: the same share for its subcategory."""
    tags = [c for c in q19.columns[q19.columns.get_loc("diff_low") + 1:]
            if q19[c].notna().any() and (cat, c) not in NO_CONCLUSION]
    prod, sub = total(q18, month, w, ["n_low"] + tags), total(q19, month, w, ["n_low"] + tags)
    st.subheader(f"Complaints in the product's low-star reviews — {span}", help=lines(
        "Bar: share of the product's low-star reviews in the window that make each complaint.",
        "Black tick: the same share for all products of its subcategory.",
        "One review can make several complaints, so the shares add up to more than 100%."))
    if not prod.n_low:
        st.info("The product has no low-star reviews in this window.")
        return
    t = pd.DataFrame({"tag": tags, "n": prod[tags].fillna(0).values, "share": (prod[tags].fillna(0) / prod.n_low).values,
                      "sub": (sub[tags].fillna(0) / sub.n_low).values if sub.n_low else None})
    t["gap"] = (t.share - t["sub"]) * 100
    t["label"] = t.tag.str.replace("_", " ").str.capitalize()
    t["fix"] = t.tag.map(lambda g: "Partly or not the brand's" if g in PARTLY else "Brand can fix")
    order = t.sort_values(["share", "sub"], ascending=False).label.tolist()
    y = alt.Y("label:N", sort=order, title=None)
    tip = [alt.Tooltip("label:N", title="Complaint"), alt.Tooltip("n:Q", format=",", title="Low-star reviews"),
           alt.Tooltip("share:Q", format=".1%", title="This product"), alt.Tooltip("sub:Q", format=".1%", title="Subcategory"),
           alt.Tooltip("gap:Q", format="+.1f", title="Difference (points)"), alt.Tooltip("fix:N", title="Fixable")]
    base = alt.Chart(t).encode(y=y)
    bar = base.mark_bar().encode(x=alt.X("share:Q", title=None, axis=alt.Axis(format="%")),
                                 color=alt.Color("fix:N", scale=FIX, title=None, legend=alt.Legend(orient="top")),
                                 tooltip=tip)
    text = base.mark_text(align="left", dx=3).encode(x="share:Q", text=alt.Text("share:Q", format=".0%"))
    tick = base.mark_tick(color="black", thickness=2, size=22).encode(x="sub:Q", tooltip=tip)
    st.caption(f"{int(prod.n_low):,} low-star reviews of the product in the window. Black tick = its subcategory.")
    st.altair_chart((bar + tick + text).properties(height=30 * len(t)), width="stretch")


def esc(text):
    """Review text as plain markdown: $ would start a formula, and * _ # < would format."""
    for ch in "\\$*_#<>[]`":
        text = text.replace(ch, "\\" + ch)
    return text


def reviews(rows, cat, asin):
    st.subheader("What customers say — review sample", help=lines(
        "Atlas holds the 10 most helpful 1-star and 10 most helpful 2-star reviews of 10,200 sampled products.",
        "Not tied to the month and window: the sample is too small to split by month.",
        "Complaints are the tagging model's, as in the charts above."))
    r = rows[0] if rows else {}
    if not r.get("most_helpful"):
        st.info("This product has no low-star reviews in the review sample.")
        return
    counts = [c for c in r["counts"] if (cat, c["_id"]) not in NO_CONCLUSION]
    options = ["Most helpful"] + [c["_id"] for c in counts]
    n = {c["_id"]: c["n"] for c in counts}
    pick = st.selectbox("Show", options, key=f"reviews_{asin}", label_visibility="collapsed",
                        format_func=lambda o: "Most helpful low-star reviews" if o == "Most helpful"
                        else f"{o.replace('_', ' ').capitalize()} ({n[o]})")
    shown = r["most_helpful"] if pick == "Most helpful" else next(
        g["reviews"] for g in r["by_complaint"] if g["_id"] == pick)
    for v in shown:
        stars = int(v["rating"])
        said = " · ".join(t.replace("_", " ").capitalize() for t in v.get("tags", [])
                          if (cat, t) not in NO_CONCLUSION) or "no complaint tagged"
        with st.container(border=True):
            st.markdown(f"<span style='color:#c5221f'>{'★' * stars}{'☆' * (5 - stars)}</span> **{esc(v['title'])}**",
                        unsafe_allow_html=True)
            st.markdown(esc(v["text"]) + ("…" if len(v["text"]) >= 600 else ""))
            st.caption(f"{v['helpful_vote']:,} found helpful · {v['year_month']}"
                       f"{' · verified purchase' if v.get('verified_purchase') else ''} · Complaints: {said}")
