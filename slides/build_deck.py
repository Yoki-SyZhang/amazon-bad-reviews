# Build the slide deck (slides/why_bad_reviews.pptx) with python-pptx.
#
# Every number on a slide comes from a query in queries/, run here, so the deck shows what the queries return.
# Charts are native PowerPoint charts: they can be opened and edited in PowerPoint.
# Canvas 960 x 540 pt. Colors: UChicago maroon, gray text, goldenrod only for thin rules.
#
#   python slides/build_deck.py          # needs .env (GCS_BUCKET) and a gcloud login, like the queries
import os
import sys
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "queries"))
from run_duckdb import run  # noqa: E402  (the same runner as the command line and the dashboard)

MAROON, GOLD, INK, GRAY, LIGHT = "800000", "EAAA00", "222222", "B4B9C0", "F7F8FA"
REPO_URL = "https://github.com/Yoki-SyZhang/amazon-bad-reviews"
SECTIONS = [("Problem", ["Business problem", "Business questions"]),
            ("Pipeline", ["Data", "Architecture"]),
            ("Analysis", ["EDA", "AI steps in the project", "Queries"]),
            ("Findings", ["Q1", "Q2", "Q3", "Conclusions"])]


def rgb(hex_):
    return RGBColor.from_string(hex_)


def box(slide, x, y, w, h, fill=None, kind=MSO_SHAPE.RECTANGLE):
    """A shape (a rectangle unless kind says otherwise); with no fill it is invisible and only holds text."""
    s = slide.shapes.add_shape(kind, Pt(x), Pt(y), Pt(w), Pt(h))
    s.line.fill.background()
    s.shadow.inherit = False                       # the default theme adds a shadow to every shape and its text
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    s.text_frame.word_wrap = True
    for side in ("left", "right", "top", "bottom"):
        setattr(s.text_frame, f"margin_{side}", 0)
    return s


def text(slide, x, y, w, h, runs, anchor=MSO_ANCHOR.TOP, fill=None, space=0):
    """A text box. runs = list of paragraphs; a paragraph = list of (text, size, color, bold).
    A paragraph that starts with "•" is a bullet: ["•", (text, size, color, bold), ...]."""
    s = box(slide, x, y, w, h, fill)
    tf = s.text_frame
    tf.vertical_anchor = anchor
    for i, para in enumerate(runs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(space if i else 0)
        p.alignment = PP_ALIGN.LEFT
        if para and para[0] == "•":
            para = para[1:]
            pPr = p._p.get_or_add_pPr()                # a hanging indent, then the bullet character
            pPr.set("marL", str(Pt(14)))
            pPr.set("indent", str(-Pt(14)))
            clr = pPr.makeelement(qn("a:buClr"), {})
            clr.append(clr.makeelement(qn("a:srgbClr"), {"val": MAROON}))
            pPr.append(clr)
            pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
            pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "•"}))
        for t, size, color, bold in para:
            r = p.add_run()
            r.text = t
            r.font.name, r.font.size, r.font.bold = "Arial", Pt(size), bold
            r.font.color.rgb = rgb(color)
    return s


def breadcrumb(slide, section, part, x=66, y=22, w=828):
    """The line above the title: every section, and the parts of the current one; the current ones in maroon."""
    runs = []
    for name, parts in SECTIONS:
        if runs:
            runs.append((" >> ", 13, GRAY, False))
        here = name == section
        runs.append((name, 13, MAROON if here else GRAY, here))
        if here:
            for p in parts:
                runs.append((" – " + p, 13, MAROON if p == part else GRAY, p == part))
    text(slide, x, y, w, 20, [runs])


def bar_chart(slide, x, y, w, h, labels, values, colors, fmt="0.0%", size=12):
    """A horizontal bar chart with one bar per label, values in fmt (percentages by default), no axes or grid."""
    data = CategoryChartData()
    data.categories = labels
    data.add_series("share", values, number_format=fmt)
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Pt(x), Pt(y), Pt(w), Pt(h), data).chart
    chart.has_legend = False
    chart.font.name, chart.font.size, chart.font.color.rgb = "Arial", Pt(size), rgb(INK)
    plot = chart.plots[0]
    plot.gap_width = 40
    plot.has_data_labels = True
    plot.data_labels.number_format, plot.data_labels.number_format_is_linked = fmt, False
    plot.data_labels.font.bold, plot.data_labels.font.size = True, Pt(size + 1)
    plot.vary_by_categories = False
    for point, c in zip(plot.series[0].points, colors):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = rgb(c)
    va, ca = chart.value_axis, chart.category_axis
    va.visible, va.has_major_gridlines = False, False
    va.minimum_scale, va.maximum_scale = min(0, min(values) * 1.3), max(values) * 1.3
    ca.format.line.fill.background()
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW   # labels stay left of negative bars
    ca.tick_labels.font.size = Pt(size)
    ca.reverse_order = True                        # first label on top
    return chart


def series_chart(slide, kind, x, y, w, h, labels, series, colors, labels_on=False, top=None):
    """A column or line chart with one series per entry of series ({name: values}), percentages, a legend on top."""
    data = CategoryChartData()
    data.categories = labels
    for name, values in series.items():
        data.add_series(name, values, number_format="0%")
    chart = slide.shapes.add_chart(kind, Pt(x), Pt(y), Pt(w), Pt(h), data).chart
    chart.font.name, chart.font.size, chart.font.color.rgb = "Arial", Pt(10), rgb("555555")
    chart.has_legend = True
    chart.legend.position, chart.legend.include_in_layout = XL_LEGEND_POSITION.TOP, False
    plot = chart.plots[0]
    for s, c in zip(plot.series, colors):
        if kind == XL_CHART_TYPE.LINE_MARKERS:
            s.format.line.color.rgb, s.format.line.width = rgb(c), Pt(2.25)
            s.smooth = False
            s.marker.style, s.marker.size = XL_MARKER_STYLE.CIRCLE, 5
            s.marker.format.fill.solid()
            s.marker.format.fill.fore_color.rgb = rgb(c)
            s.marker.format.line.color.rgb = rgb(c)
        else:
            s.format.fill.solid()
            s.format.fill.fore_color.rgb = rgb(c)
    if kind != XL_CHART_TYPE.LINE_MARKERS:
        plot.gap_width, plot.overlap = 60, -10
    if labels_on:
        plot.has_data_labels = True
        plot.data_labels.number_format, plot.data_labels.number_format_is_linked = "0%", False
        plot.data_labels.font.size = Pt(9)
    va, ca = chart.value_axis, chart.category_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb("E5E5E5")
    va.format.line.fill.background()
    va.tick_labels.number_format, va.tick_labels.number_format_is_linked = "0%", False
    va.minimum_scale = 0
    if top:
        va.maximum_scale = top
    ca.format.line.color.rgb = rgb("BBBBBB")
    ca.tick_labels.font.size = Pt(9)
    return chart


def badge(slide, x, y, size, label, fill=MAROON, kind=MSO_SHAPE.RECTANGLE):
    """A filled square (or circle) with a short white label in the middle, e.g. "Q1" or "1"."""
    s = box(slide, x, y, size, size, fill, kind)
    s.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = s.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name, r.font.size, r.font.bold = "Arial", Pt(size * 0.42), True
    r.font.color.rgb = rgb("FFFFFF")
    return s


def table(slide, x, y, widths, header_h, row_h, rows, margin=8):
    """A native table: a maroon header row, then rows on alternating white / light gray.
    rows = [header, row, row, ...]; each cell is a list of (text, size, color, bold) runs."""
    t = slide.shapes.add_table(len(rows), len(widths), Pt(x), Pt(y), Pt(sum(widths)),
                               Pt(header_h + row_h * (len(rows) - 1))).table
    for j, w in enumerate(widths):
        t.columns[j].width = Pt(w)
    for i, row in enumerate(rows):
        t.rows[i].height = Pt(header_h if i == 0 else row_h)
        for j, runs in enumerate(row):
            c = t.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = rgb(MAROON if i == 0 else (LIGHT if i % 2 == 0 else "FFFFFF"))
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.margin_left = c.margin_right = Pt(margin)
            p = c.text_frame.paragraphs[0]
            for t_, size, color, bold in runs:
                r = p.add_run()
                r.text = t_
                r.font.name, r.font.size, r.font.bold = "Arial", Pt(size), bold
                r.font.color.rgb = rgb("FFFFFF" if i == 0 else color)
    return t


def node(slide, x, y, w, h, title, body, color, sizes=(11, 9.5)):
    """A diagram box: light fill, a colored rail on the left, a bold name and one line on what it does."""
    box(slide, x, y, w, h, LIGHT)
    box(slide, x, y, 4, h, color)
    text(slide, x + 10, y, w - 14, h, [[(title, sizes[0], INK, True)], [(body, sizes[1], "444444", False)]],
         MSO_ANCHOR.MIDDLE, space=2)
    return (x, y, w, h)


def arrow(slide, a, b, side_a="r", side_b="l", label=None, elbow=False, at=None):
    """An arrow from one side of node a to one side of node b (sides: l, r, t, b), with an optional label."""
    def point(n, side):
        x, y, w, h = n
        return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h),
                "tr": (x + w, y), "bl": (x, y + h)}[side]
    (x1, y1), (x2, y2) = point(a, side_a), point(b, side_b)
    c = slide.shapes.add_connector(MSO_CONNECTOR.ELBOW if elbow else MSO_CONNECTOR.STRAIGHT,
                                   Pt(x1), Pt(y1), Pt(x2), Pt(y2))
    c.line.color.rgb, c.line.width = rgb("8A8F98"), Pt(1.25)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    if label:                                      # at = (x, y) of the label's top-left, else above the middle
        lx, ly = at or (min(x1, x2) - 20, (y1 + y2) / 2 - 15)
        text(slide, lx, ly, max(abs(x2 - x1) + 40, 90), 12, [[(label, 7.5, "666666", False)]])
    return c


def page(prs, section, part, title):
    """A content slide: the breadcrumb, the title, a hairline rule and the slide number."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    breadcrumb(s, section, part)
    text(s, 66, 44, 828, 44, [[(title, 30, MAROON, True)]], MSO_ANCHOR.BOTTOM)
    box(s, 66, 98, 828, 1, "DDDDDD")
    text(s, 854, 508, 40, 16, [[(str(len(prs.slides)), 10, GRAY, False)]])
    return s


def title_slide(prs):
    """Project title, data, course and author; no breadcrumb or slide number."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    box(s, 0, 0, 960, 540, MAROON)
    box(s, 0, 0, 12, 540, GOLD)
    text(s, 66, 64, 828, 200, [[("Decoding Bad Reviews on Amazon", 46, "FFFFFF", True)]], MSO_ANCHOR.BOTTOM)
    link = text(s, 66, 270, 828, 24, [[(REPO_URL, 14, GOLD, False)]])
    link.text_frame.paragraphs[0].runs[0].hyperlink.address = REPO_URL      # clickable in slide show
    box(s, 66, 310, 120, 3, GOLD)
    text(s, 66, 330, 828, 24, [[("Turning customer complaints into business insights for beauty and health brands", 18,
                                 "F0E0E0", False)]])
    text(s, 66, 420, 760, 60, [[("Siyu Zhang", 18, "FFFFFF", True)],
                               [("ADSP 32030 Scalable Data Systems  ·  Final project  ·  Data: Amazon Reviews 2023", 13, "F0E0E0", False)]], space=6)


def slide_problem(prs):
    """The business problem: who uses review data, what they do today, what this project adds; one product as example."""
    s = page(prs, "Problem", "Business problem", "Why do customers give bad reviews?")
    B, M = 12.5, 13                                # bullet and heading sizes
    blocks = [
        ("Users: brand managers and Amazon sellers", 76, [
            ["•", ("Beauty and health brands that sell on Amazon and read their reviews to improve products", B, INK, False)]]),
        ("Common practice today: watch the average star rating", 128, [
            ["•", ("The average shows that a product has a problem, not what it is", B, INK, False)],
            ["•", ("The reason sits in the review text, which nobody breaks down", B, INK, False)],
            ["•", ("No reason, no fix: the same complaint keeps coming back", B, INK, False)]]),
        ("What this project adds: low-star reviews broken down into complaints", 156, [
            ["•", ("Complaints: ", B, MAROON, True), ("which ones bad products get more than similar good ones, "
                   "and which the brand can fix", B, INK, False)],
            ["•", ("Attributes and brands: ", B, MAROON, True), ("which ones go with more low-star reviews",
                   B, INK, False)],
            ["•", ("Early warning: ", B, MAROON, True), ("which products are starting to get worse", B, INK, False)],
            ["•", ("Dashboard: ", B, MAROON, True), ("from category down to one product, plus a chat for new "
                   "questions", B, INK, False)]]),
    ]
    y = 118
    for i, (heading, h, bullets) in enumerate(blocks):
        box(s, 66, y, 530, h, LIGHT if i % 2 == 0 else "FFFFFF")
        text(s, 80, y + 14, 502, h - 18, [[(heading, M, MAROON, True)]] + bullets, space=5)
        y += h + 6

    q = run("q04")[0].df().set_index("parent_asin").loc["B0C6SJNY6M"]
    category = {"Beauty": "Beauty & Personal Care", "Health": "Health & Household"}[q.category]
    complaint = q.top_tag.replace("_", " ").capitalize()
    box(s, 614, 118, 280, 372, LIGHT)
    box(s, 614, 118, 5, 372, MAROON)
    text(s, 632, 134, 250, 110, [[("EXAMPLE", 10, MAROON, True)],
                                 [("Vital Proteins Collagen Coffee Creamer", 14, INK, True)],
                                 [("Category: ", 11, "555555", True), (category, 11, "555555", False)],
                                 [("Subcategory: ", 11, "555555", True), (q.subcat, 11, "555555", False)]], space=4)
    box(s, 632, 244, 250, 1, "DDDDDD")
    text(s, 632, 256, 250, 18, [[("Share of reviews with 1 or 2 stars", 11, INK, True)]])
    bar_chart(s, 626, 276, 262, 104, ["This product", "Subcategory average"],
              [float(q.low_star_rate), float(q.subcat_rate)], [MAROON, GRAY])
    box(s, 632, 394, 250, 1, "DDDDDD")
    text(s, 632, 408, 250, 70, [[("Top complaint: ", 13, INK, True), (complaint, 13, MAROON, True)],
                                [(f"{q.top_share:.0%}", 13, MAROON, True),
                                 (" of its low-star reviews mention it", 13, INK, False)]], space=6)


def slide_questions(prs):
    """The three questions, and the approach: build the data, then use it in a dashboard from overview to detail."""
    s = page(prs, "Problem", "Business questions", "Three questions and the approach")
    questions = ["Which complaints do bad products get more than good ones, and which can the brand fix?",
                 "Which product attributes and brands go with a high share of low-star reviews?",
                 "Can a rising share of low-star reviews warn early that a product is getting worse?"]
    for i, q in enumerate(questions):
        x = 66 + i * 280
        box(s, x, 118, 268, 82, LIGHT)
        badge(s, x + 12, 141, 34, f"Q{i + 1}")
        text(s, x + 56, 118, 204, 82, [[(q, 12, INK, True)]], MSO_ANCHOR.MIDDLE)
    text(s, 66, 208, 828, 18, [[("Definitions: ", 11, "555555", True),
                                ("low-star = 1 or 2 stars; good / mid / bad = thirds by low-star share within a "
                                 "subcategory (products with at least 100 reviews)", 11, "555555", False)]])

    # left: build the data in four steps
    box(s, 66, 238, 370, 252, LIGHT)
    text(s, 80, 250, 342, 40, [[("Build the data: an LLM labels a sample of cleaned reviews, and a smaller model "
                                 "learns from it to tag all of them", 12.5, MAROON, True)]])
    steps = [("Clean: ", "Spark removes duplicates and joins each review with its product details"),
             ("Label: ", "an LLM defines the complaint types and labels a sample of low-star reviews"),
             ("Distill: ", "a small Spark model learns to copy the LLM's labels"),
             ("Tag: ", "the model tags every low-star review with its complaints")]
    for i, (lead, step) in enumerate(steps):
        y = 300 + i * 47
        badge(s, 80, y, 24, str(i + 1), kind=MSO_SHAPE.OVAL)
        text(s, 114, y + 2, 308, 44, [[(lead, 12, MAROON, True), (step, 12, INK, False)]])

    # right: use the data, from overview to detail
    box(s, 448, 238, 446, 252, LIGHT)
    text(s, 462, 250, 418, 20, [[("Use the data: a dashboard from overview to detail", 13, MAROON, True)]])
    levels = [("Overview", "All categories side by side: review volume, low-star share and products in alert"),
              ("Category", "One category in depth: its complaints, subcategories, brands, product attributes and "
                           "the products getting worse"),
              ("Product", "One product in detail: its low-star share against its subcategory, its complaints and "
                          "what customers wrote"),
              ("Chat", "Questions in plain English, answered from the data, with the queries it ran")]
    for i, (name, what) in enumerate(levels):
        y = 278 + i * 44
        box(s, 462, y, 78, 38, [MAROON, "8B0000", "245B64", "007C89"][i])
        text(s, 462, y, 78, 38, [[(name, 12, "FFFFFF", True)]], MSO_ANCHOR.MIDDLE).text_frame.paragraphs[0] \
            .alignment = PP_ALIGN.CENTER
        text(s, 550, y, 330, 38, [[(what, 11.5, INK, False)]], MSO_ANCHOR.MIDDLE)
    text(s, 462, 454, 418, 32, [[("Brand teams can keep using the dashboard, look at the data they need, and turn it "
                                  "into business insights.", 12, MAROON, True)]], MSO_ANCHOR.MIDDLE)


def slide_data(prs):
    """Where the data comes from, how big it is, and what made it hard."""
    s = page(prs, "Pipeline", "Data", "Data: sources, size, challenges")
    d = run("q24")[0].df()
    assert (d.diff_reviews == 0).all()             # q24's own check
    main, comp = d[d.dataset == "main"], d[d.dataset == "comparison"]
    by = main.set_index("category")
    beauty, health = by.loc["Beauty_and_Personal_Care"], by.loc["Health_and_Household"]
    import gcsfs                                   # the raw files' size, measured in GCS
    raw_gb = gcsfs.GCSFileSystem(token="google_default").du(os.environ["GCS_BUCKET"].replace("gs://", "") + "/raw") / 1e9

    # left: the source and its size
    box(s, 66, 118, 262, 372, "F6ECEC")
    box(s, 66, 118, 262, 34, MAROON)
    text(s, 80, 118, 240, 34, [[("Source: Amazon Reviews 2023", 13, "FFFFFF", True)]], MSO_ANCHOR.MIDDLE)
    text(s, 80, 160, 236, 50, [[("Released by the McAuley Lab (UC San Diego) for research; downloaded from Hugging "
                                 "Face into Cloud Storage", 11, INK, False)]])
    facts = [(f"{raw_gb:.1f} GB", "raw JSON of reviews and product details, Beauty and Health"),
             (f"{main.reviews.sum() / 1e6:.1f}M", f"reviews after cleaning, {main.first_month.min()[:4]} to "
                                                   f"{main.last_month.max()[:4]}"),
             (f"{main.n_low.sum() / 1e6:.1f}M", "low-star reviews to explain"),
             (f"{comp.reviews.sum() / 1e6:.0f}M", f"reviews in {len(comp)} comparison categories, used on the "
                                                  "Overview page")]
    for i, (big, label) in enumerate(facts):
        y = 222 + i * 66
        box(s, 80, y - 6, 3, 52, GOLD)
        text(s, 92, y - 6, 224, 60, [[(big, 22, MAROON, True)], [(label, 10.5, INK, False)]])

    # right: the challenges and how each was handled
    text(s, 346, 118, 548, 18, [[("Challenges and how they were handled", 13, MAROON, True)]])
    B = 11.5
    rows = [[[("Challenge", 12, INK, True)], [("How it was handled", 12, INK, True)]],
            [[("Too big for one laptop: ", B, MAROON, True), ("one category alone runs out of 8 GB of memory",
                                                              B, INK, False)],
             [("Cleaned and aggregated on a Spark cluster (Dataproc)", B, INK, False)]],
            [[("Duplicate reviews: ", B, MAROON, True),
              (f"{main.duplicates_removed.sum():,} ({main.duplicates_removed.sum() / main.raw_reviews.sum():.0%}), "
               "same user, product and time", B, INK, False)],
             [("Dropped during cleaning", B, INK, False)]],
            [[("Inconsistent field names: ", B, MAROON, True), ('"Skin Type" and "Skin type" in the same product',
                                                                B, INK, False)],
             [("Fixed schema; field names matched without case", B, INK, False)]],
            [[("Missing product fields: ", B, MAROON, True),
              (f"price {beauty.price_missing:.0%} / {health.price_missing:.0%}, scent {beauty.scent_missing:.0%} / "
               f"{health.scent_missing:.0%} (Beauty / Health)", B, INK, False)],
             [('Products kept; a missing value becomes "unknown"', B, INK, False)]],
            [[("No complaint labels: ", B, MAROON, True), (f"{main.n_low.sum() / 1e6:.1f}M low-star reviews have only "
                                                           "text", B, INK, False)],
             [("An LLM labels a sample; a Spark model tags the rest", B, INK, False)]],
            [[("Incomplete recent months: ", B, MAROON, True), ("reviews from 2023-04 on were not all collected",
                                                                B, INK, False)],
             [("2023-03 used as the latest complete month", B, INK, False)]]]
    table(s, 346, 142, [312, 228], 28, 53, rows)


def slide_architecture(prs):
    """The pipeline as a diagram: each tool does one job; the data is stored once in Cloud Storage."""
    s = page(prs, "Pipeline", "Architecture", "Architecture")
    STORE, PROC, AI, SERVE = "A3AAB3", MAROON, "2F6EBA", "3C8D50"    # light gray, maroon, blue, green
    xs, w, h = [66, 208, 350, 492, 634, 776], 118, 76       # six columns, left to right
    ya, yb = 124, 250                                       # two rows
    src = node(s, xs[0], ya, w, h, "Amazon Reviews 2023", "JSON files on Hugging Face", STORE)
    raw = node(s, xs[1], ya, w, h, "Cloud Storage", "raw JSON, stored once", STORE)
    spark = node(s, xs[2], ya, w, h, "Spark on Dataproc", "clean, join, aggregate, draw samples", PROC)
    pq = node(s, xs[3], ya, w, h, "Cloud Storage", "Parquet tables: silver and gold", STORE)
    duck = node(s, xs[4], ya, w, h, "DuckDB", "SQL on the Parquet files in place", PROC)
    dash = node(s, xs[5], ya, w, h, "Streamlit dashboard", "Overview, Category, Product", SERVE)
    llm = node(s, xs[2], yb, w, h, "DeepSeek LLM", "defines complaint types, labels a sample", AI)
    ml = node(s, xs[3], yb, w, h, "Spark ML", "learns the labels, tags every low-star review", PROC)
    atlas = node(s, xs[4], yb, w, h, "MongoDB Atlas", "review sample, tags, Atlas Search", STORE)
    chat = node(s, xs[5], yb, w, h, "Chat page", "DeepSeek + MongoDB MCP server, read-only", SERVE)
    for a_, b_ in [(src, raw), (raw, spark), (spark, pq), (pq, duck), (duck, dash), (llm, ml), (ml, atlas),
                   (atlas, chat)]:
        arrow(s, a_, b_)
    arrow(s, spark, llm, "b", "t")
    arrow(s, ml, pq, "t", "b")
    arrow(s, atlas, dash, "tr", "bl")

    legend = [("Storage", STORE), ("Processing and query", PROC), ("AI", AI), ("App", SERVE)]
    for i, (name, c) in enumerate(legend):
        x = 66 + i * 150
        box(s, x, 338, 10, 10, c)
        text(s, x + 16, 335, 130, 16, [[(name, 10, "555555", False)]])

    text(s, 66, 104, 400, 14, [[("SIMPLIFIED VIEW", 9, MAROON, True)]])
    cards = [("Tables stored once, read in place",
              ["Every table, from the raw JSON to the summaries, is kept once in Cloud Storage, and DuckDB "
               "queries it there without a download",
               "Atlas gets only what the app reads as documents: a review sample and complaint summaries"], STORE),
             ("Scaled out where needed",
              ["The full review data does not fit in a laptop's memory, so Spark cleans it on a cluster",
               "Spark shrinks it to small summary tables, which DuckDB queries on a laptop in seconds"], PROC),
             ("The right store for each use",
              ["Parquet files in Cloud Storage (GCP) for SQL over large tables of counts and rates",
               "MongoDB Atlas for review texts as documents: text search, product lookups and the chat page"],
              STORE)]
    for i, (lead, bullets, c) in enumerate(cards):
        x = 66 + i * 280
        box(s, x, 362, 268, 4, c)
        box(s, x, 366, 268, 106, LIGHT)
        text(s, x + 14, 372, 242, 100, [[(lead, 12.5, INK, True)]] + [["•", (b, 10.5, INK, False)] for b in bullets],
             space=3)
    box(s, 66, 477, 828, 1, "BBBBBB")
    text(s, 66, 482, 828, 14, [[("The full architecture flow, with every Spark job and table: see Appendix 1.  "
                                 "What each storage layer holds: see Appendix 2", 10, "777777", False)]])


def slide_eda_shape(prs):
    """EDA: how stars, years, products and subcategories are distributed, and what each did to the design."""
    s = page(prs, "Analysis", "EDA", "EDA: shape and distributions")
    MAIN = {"Beauty_and_Personal_Care": "Beauty", "Health_and_Household": "Health"}
    BEAUTY, HEALTH = MAROON, "007C89"
    stars = run("q13")[0].df()
    stars = stars[stars.category.isin(MAIN)].groupby(["category", "rating"]).n_reviews.sum().unstack(0)
    stars = stars / stars.sum()
    months = run("q10")[0].df()
    months = months[months.category.isin(MAIN) & (months.year_month <= "2023-03")]   # the latest complete month
    years = months.assign(year=months.year_month.str[:4]).groupby(["category", "year"])[["n_reviews", "n_low"]].sum()
    years = (years.n_low / years.n_reviews).unstack(0).loc["2013":]
    q = run("q25")[0].df().set_index("category")
    assert (q.diff_reviews == 0).all()             # q25's own check
    b, h = q.loc["Beauty_and_Personal_Care"], q.loc["Health_and_Household"]

    def panel(x, heading, takeaway):
        box(s, x, 112, 404, 248, LIGHT)
        text(s, x + 14, 120, 380, 18, [[(heading, 12.5, MAROON, True)]])
        text(s, x + 14, 324, 380, 32, [[("→ ", 11, MAROON, True), (takeaway, 11, INK, False)]], MSO_ANCHOR.MIDDLE)

    panel(66, "Star ratings: two thirds are 5 stars, and 1 star beats 2, 3 and 4",
          "The average hides the unhappy customers, so products are compared by their share of 1–2 star reviews")
    series_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 74, 140, 388, 184, [f"{r} star" for r in stars.index],
                 {MAIN[c]: stars[c].tolist() for c in MAIN}, [BEAUTY, HEALTH], labels_on=True, top=0.8)
    first, last = years.index[0], years.index[-1]
    panel(490, "Low-star share by year: rising since 2016 in both categories",
          "A product's rise is judged against products not in alert in the same months, not against a fixed level")
    series_chart(s, XL_CHART_TYPE.LINE_MARKERS, 498, 140, 388, 184,
                 [f"'{y[2:]}" + ("*" if y == "2023" else "") for y in years.index],
                 {MAIN[c]: years[c].tolist() for c in MAIN}, [BEAUTY, HEALTH], top=0.25)
    text(s, 790, 140, 96, 12, [[("* 2023: Jan–Mar", 8, "777777", False)]])

    cards = [("A few products hold most of the reviews",
              [f"Half of all products have {b.median_reviews_per_product:.0f} reviews or fewer",
               f"Products with ≥ 100 reviews: {b.share_products_100plus:.1%} / {h.share_products_100plus:.1%} of products, "
               f"{b.share_reviews_100plus:.0%} / {h.share_reviews_100plus:.0%} of reviews (Beauty / Health)"],
              "Only products with ≥ 100 reviews are put in tiers"),
             ("Subcategories differ a lot",
              [f"Low-star share across subcategories: {b.subcat_rate_min:.0%}–{b.subcat_rate_max:.0%} in Beauty, "
               f"{h.subcat_rate_min:.0%}–{h.subcat_rate_max:.0%} in Health",
               "Each type of product has its own normal level of complaints"],
              "Products are ranked within their subcategory")]
    for i, (heading, bullets, design) in enumerate(cards):
        x = 66 + i * 284
        box(s, x, 372, 272, 118, LIGHT)
        text(s, x + 14, 380, 248, 108, [[(heading, 12, MAROON, True)]] +
             [["•", (t, 10.5, INK, False)] for t in bullets] + [[("→ ", 10.5, MAROON, True), (design, 10.5, INK, True)]],
             space=3)
    box(s, 634, 372, 260, 118, "F6ECEC")
    box(s, 634, 372, 5, 118, MAROON)
    text(s, 650, 380, 236, 108, [[("WHAT SURPRISED US", 10, MAROON, True)],
                                 ["•", (f"More 1-star reviews ({stars.iloc[0].mean():.0%}) than 2, 3 or 4 stars: "
                                        "unhappy customers tend to go all the way down", 10.5, INK, False)],
                                 ["•", ("Low-star share up from 2016 to 2022: " + ", ".join(
                                     f"{MAIN[c]} {years.loc['2016', c]:.0%} → {years.loc['2022', c]:.0%}" for c in MAIN),
                                        10.5, INK, False)]],
         space=4)


def slide_eda_quality(prs):
    """EDA: what the data quality checks showed, the minimum sizes every number needs, and what each changed."""
    s = page(prs, "Analysis", "EDA", "EDA: data quality that shaped the design")
    MAIN = ["Beauty_and_Personal_Care", "Health_and_Household"]
    kpi = run("q10")[0].df()
    yoy = kpi[kpi.year_month >= "2022-10"].groupby("year_month").reviews_per_day_yoy_pct.median() / 100
    d = run("q24")[0].df().set_index("category").loc[MAIN]
    attr = run("q03")[0].df()
    unknown = attr[(attr.value == "unknown") & attr.attribute.isin(["price_band", "scent"])].bad_share
    q25 = run("q25")[0].df().set_index("category").loc[MAIN]
    out = run("q23")[0].df().set_index("measure")
    o = lambda m, f="sum": getattr(out.loc[m, ["beauty", "health"]], f)()
    alerts = run("q12")[0].df().set_index(["category", "year_month"]).loc[[(c, "2023-03") for c in MAIN]]
    brands = run("q05")[0].df()

    # top left: what the data showed -> what it changed
    B = 10
    rows = [[[("What the data showed", 10.5, INK, True)], [("What it changed", 10.5, INK, True)]],
            [[("Recent months incomplete: ", B, MAROON, True),
              (f"reviews per day {yoy['2023-04']:.0%} vs a year before in 2023-04, {yoy['2023-08']:.0%} in 2023-08, "
               "in all 10 categories at once", B, INK, False)],
             [("2023-03 is the latest complete month. Later months are kept, marked incomplete", B, INK, False)]],
            [[("Product fields missing: ", B, MAROON, True),
              (f"price {d.price_missing.min():.0%}–{d.price_missing.max():.0%}, scent {d.scent_missing.min():.0%}–"
               f"{d.scent_missing.max():.0%} of products", B, INK, False)],
             [(f'Kept as "unknown". Unknown groups are in the bad tier {unknown.min():.2f}–{unknown.max():.2f} '
               "of the time, as expected (1/3)", B, INK, False)]],
            [[("Outliers: ", B, MAROON, True),
              (f"only {o('price_extreme_tiered'):.0f} tiered products under $1 or ≥ $1,000. Days with ≥ 50 reviews "
               f"for one product hold {o('burst_review_share', 'max'):.1%} of reviews, mostly 5 stars", B, INK, False)],
             [("Kept: too few to move the results. Review bursts noted as a limitation", B, INK, False)]]]
    table(s, 66, 112, [318, 250], 22, 46, rows)

    # top right: the drop that set the latest month
    box(s, 646, 112, 248, 160, LIGHT)
    text(s, 656, 116, 232, 28, [[("Reviews per day vs a year before", 10.5, MAROON, True)],
                                [("median of 10 categories; maroon = incomplete", 8.5, "666666", False)]])
    data = CategoryChartData()
    data.categories = [f"{m[2:4]}-{m[5:]}" for m in yoy.index]
    data.add_series("change", yoy.tolist(), number_format="0%")
    chart = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(648), Pt(146), Pt(244), Pt(124), data).chart
    chart.has_legend = False
    chart.font.name, chart.font.size, chart.font.color.rgb = "Arial", Pt(8), rgb("555555")
    plot = chart.plots[0]
    plot.gap_width, plot.vary_by_categories = 40, False
    for point, m in zip(plot.series[0].points, yoy.index):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = rgb(GRAY if m <= "2023-03" else MAROON)
    va, ca = chart.value_axis, chart.category_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = -1, 0.5, 0.5
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb("E5E5E5")
    va.format.line.fill.background()
    va.tick_labels.number_format, va.tick_labels.number_format_is_linked = "0%", False
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    ca.tick_labels.font.size = Pt(7)
    ca.format.line.color.rgb = rgb("BBBBBB")

    # bottom: minimum sizes
    text(s, 66, 284, 828, 18, [[("Minimum sizes: ", 12, MAROON, True),
                                ("a rate from a few reviews jumps by chance, so every number needs enough data behind it",
                                 12, INK, False)]])
    judged = alerts.products_judged.sum()
    tiered = q25.products_100plus.sum()
    cards = [("Product tiers", "≥ 100 reviews",
              [f"Only {q25.share_products_100plus.min():.1%}–{q25.share_products_100plus.max():.1%} of products have "
               f"≥ 100 reviews, but they hold {q25.share_reviews_100plus.min():.0%}–"
               f"{q25.share_reviews_100plus.max():.0%} of all reviews",
               f"Half of all products have {q25.median_reviews_per_product.max():.0f} reviews or fewer, too few "
               "for a stable rate"],
              f"{tiered:,} products get a tier, and they cover most reviews"),
             ("Subcategory groups", "≥ 30 tiered products",
              ["Tiers are thirds within a subcategory, and a few products cannot be cut into thirds fairly",
               'So smaller subcategories are pooled into one "Other" group'],
              f"{q25.tier_groups.min()}–{q25.tier_groups.max()} groups per category, each big enough to cut"),
             ("Early-warning alerts", "≥ 30 reviews per window",
              ["An alert compares the last 6 months with the 6 months before",
               "With fewer than 30 reviews in a window, the rate jumps by chance, so the product is not judged"],
              f"In 2023-03, {judged:,} tiered products ({judged / tiered:.0%}) had enough reviews to be judged"),
             ("Brands", "≥ 3 products",
              ["A brand is compared within its subcategory, so it needs ≥ 3 products and ≥ 1,000 reviews there, "
               "among ≥ 10 such brands",
               "Attribute values (Q2) need ≥ 50 products the same way (≥ 30 on the dashboard)"],
              f"{len(brands)} subcategories have enough brands to name the worst one")]
    for i, (name, rule, facts, effect) in enumerate(cards):
        x = 66 + i * 210
        box(s, x, 308, 198, 4, MAROON)
        box(s, x, 312, 198, 178, LIGHT)
        text(s, x + 10, 318, 180, 170, [[(name, 10.5, INK, True)], [(rule, 13, MAROON, True)]] +
             [["•", (f, 10, INK, False)] for f in facts] + [[("→ ", 10, MAROON, True), (effect, 10, INK, True)]],
             space=4)


def slide_ai(prs):
    """The AI steps: DeepSeek finds the complaint types and labels a sample, Spark ML tags every low-star review,
    the Chat page asks Atlas through the MCP server; and how each output is checked."""
    s = page(prs, "Analysis", "AI steps in the project", "AI steps: complaint labeling and the chat page")
    import json
    import duckdb
    import gcsfs
    data = HERE.parent / "data"
    lines = lambda f: [json.loads(l) for l in open(data / f)]
    found = lines("phrases.jsonl")                                     # DeepSeek's phrases per discovery review
    clusters = len(lines("clusters_beauty.jsonl"))
    labels = {c: lines(f"labels_{c}.jsonl") + lines(f"labels_extra_{c}.jsonl") for c in ("beauty", "health")}
    types = {c: len([k for k in v[0]["tags"] if k != "other"]) for c, v in labels.items()}
    every = labels["beauty"] + labels["health"]
    extra = sum(r.get("split", "extra") == "extra" for r in every)     # labeled for training only
    kept = sum(v is not None for r in every for k, v in r["tags"].items() if k != "other")
    dropped = sum(len(r.get("dropped", {})) for r in every)
    f1 = lines("tag_model_metrics.json")                               # the model scored against DeepSeek
    unused = {("Beauty_and_Personal_Care", "container_leak"), ("Health_and_Household", "inaccurate_reading")}
    strong = sum(m["f1"] >= 0.7 for m in f1 if (m["category"], m["tag"]) not in unused)
    root = os.environ["GCS_BUCKET"].rstrip("/")
    con = duckdb.connect()
    con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))
    tagged = con.sql(f"SELECT count(*) FROM read_parquet('{root}/gold/review_tags/**/*.parquet')").fetchall()[0][0]

    AI, PROC = "2F6EBA", MAROON                    # the same colors as the architecture slide
    text(s, 66, 106, 828, 18, [[("Build the labels: an LLM labels a sample, and a Spark model learns its judgement "
                                 "to tag every low-star review", 12.5, MAROON, True)]])
    steps = [("Discover", "DeepSeek, KMeans", AI,
              [f"DeepSeek splits {len(found):,} low-star reviews into {sum(len(r['complaints']) for r in found):,} "
               "short complaint phrases, with no types given",
               f"A sentence model turns the phrases into vectors, and KMeans groups them ({clusters} per category)",
               "DeepSeek names each cluster, and similar clusters are merged by hand"],
              f"{types['beauty']} complaint types in Beauty, {types['health']} in Health"),
             ("Label", "DeepSeek", AI,
              ["Each review gets a yes or no for every type, and every yes must quote the review",
               f"A sample of {len(every) - extra:,}, plus {extra:,} more to teach the rare complaints"],
              f"{len(every):,} labeled reviews"),
             ("Distill", "Spark ML", PROC,
              ["One LLM call per review is too slow and costly for millions of reviews",
               "So a small model (TF-IDF + logistic regression, one per complaint) learns DeepSeek's labels"],
              "Scored on labeled reviews it never saw"),
             ("Tag", "Spark ML", PROC,
              ["The model, retrained on all labels, runs on Dataproc over every low-star review",
               "All results use these tags, so every product, brand and month is counted the same way"],
              f"{tagged:,} low-star reviews tagged")]
    for i, (name, tool, color, facts, result) in enumerate(steps):
        x = 66 + i * 212
        box(s, x, 130, 192, 4, color)
        box(s, x, 134, 192, 166, LIGHT)
        badge(s, x + 10, 142, 24, str(i + 1), fill=color, kind=MSO_SHAPE.OVAL)
        text(s, x + 42, 142, 146, 24, [[(name + "  ", 12.5, INK, True), (tool, 9.5, color, True)]], MSO_ANCHOR.MIDDLE)
        text(s, x + 10, 172, 174, 126, [["•", (f, 10, INK, False)] for f in facts] +
             [[("→ ", 10, MAROON, True), (result, 10, INK, True)]], space=3)
        if i < 3:
            arrow(s, (x, 134, 192, 166), (x + 212, 134, 192, 166))

    # bottom left: the Chat page
    box(s, 66, 312, 300, 4, AI)
    box(s, 66, 316, 300, 174, LIGHT)
    text(s, 78, 322, 276, 166, [
        [("Chat page: DeepSeek asks the data through the MongoDB MCP server", 12, MAROON, True)],
        ["•", ("A question in plain English → DeepSeek writes MongoDB queries → the MCP server runs them on Atlas → "
               "DeepSeek answers from the results", 10, INK, False)],
        ["•", ("Read-only in three layers: the server's read-only mode, only its five read tools, and a database "
               "user that cannot read the LLM labels", 10, INK, False)],
        ["•", ("The page tells a brand team what it can ask: products, brands, months, complaints and reviews",
               10, INK, False)],
        ["•", ("Every answer lists the queries it ran, so it can be checked", 10, INK, False)]], space=4)

    # bottom right: how each AI output is checked
    text(s, 386, 312, 508, 18, [[("How the AI output is checked", 12, MAROON, True)]])
    checks = [("Quotes, by code",
               ["Every yes must quote the review word for word",
                f"{dropped} of {kept + dropped:,} quotes ({dropped / (kept + dropped):.1%}) were not in the review, "
                "so those tags were dropped"]),
              ("Labels, by hand",
               ["100 labeled reviews read one by one",
                "Most of DeepSeek's tags were right; the few errors were borderline cases, not one type"]),
              ("Model, against DeepSeek",
               [f"F1 on held-out reviews: {strong} of {len(f1)} complaint types reach ≥ 0.7, so they are used as "
                "measured",
                "The rest give an estimate or a direction only"]),
              ("Chat answers, by SQL",
               ["The demo answers were recomputed with DuckDB on the full data",
                "All of them match"])]
    for i, (name, facts) in enumerate(checks):
        x, y = 386 + (i % 2) * 258, 334 + (i // 2) * 80
        box(s, x, y, 250, 76, LIGHT)
        box(s, x, y, 4, 76, MAROON)
        text(s, x + 12, y + 5, 232, 70, [[(name, 10.5, INK, True)]] + [["•", (f, 10, INK, False)] for f in facts],
             space=1)
    box(s, 66, 500, 760, 1, "BBBBBB")
    text(s, 66, 505, 760, 14, [[("How well the tagging model matches DeepSeek's labels, for each complaint: see "
                                 "Appendix 3", 10, "777777", False)]])


def slide_queries(prs):
    """The queries by job (complexity), how the results are checked (ask it twice), and performance."""
    s = page(prs, "Analysis", "Queries", "Queries: built for each purpose, checked and fast")
    import re
    import pandas as pd
    import run_mongo
    from pymongo import MongoClient
    qdir = HERE.parent / "queries"
    files = {p.name[:3]: p for p in sorted(qdir.glob("*/q*"))}          # q01 -> queries/duckdb/q01_....sql
    q01 = run("q01")[0].df()
    both = run("q09")[0].df().merge(pd.DataFrame(run_mongo.run("q08")[0]), on=["category", "tag"],
                                     suffixes=("_sql", "_mql"))
    twice = sum((both[f"{t}_sql"] - both[f"{t}_mql"]).abs().max() for t in ("good", "mid", "bad"))
    readme = (qdir / "README.md").read_text()
    secs = [float(x) for x in re.findall(r"`duckdb/.*\| ([\d.]+) s \|", readme)]    # DuckDB rows only
    # the product page's query, explained with and without its index (the read-only user can run explain)
    db = MongoClient(os.environ["MONGODB_URI_READONLY"])[os.environ["MONGODB_DB"]]
    asin = db.products.find_one(sort=[("_id", 1)])["_id"]
    find = {"find": "reviews", "filter": {"parent_asin": asin, "rating": {"$lte": 2}}, "sort": {"helpful_vote": -1}}
    seen = lambda hint: db.command({"explain": {**find, "hint": hint}, "verbosity": "executionStats"}
                                   )["executionStats"]["totalDocsExamined"]
    scan, indexed = seen({"$natural": 1}), seen("parent_asin_1_rating_1")

    # top: every query, grouped by the job it does
    def count(names):
        n = [q for q in names if q in files]
        mql = sum(files[q].suffix == ".js" for q in n)
        return f"{len(n)}" + (f"  ({len(n) - mql} SQL, {mql} MQL)" if mql else "  (SQL)")
    nums = lambda a, b: [f"q{i:02d}" for i in range(a, b + 1)]
    B = 9.5
    groups = [("Answer the questions", nums(2, 7),
               "Q1 complaints the bad tier has more of; Q2 attributes and brands with high low-star rates; Q3 a "
               "backtest of the early warning; keyword search against the LLM labels",
               "UNPIVOT, GROUPING SETS, window ranks with QUALIFY, RANGE windows over months, Atlas Search"),
              ("Check key numbers two ways", ["q01", "q08", "q09"],
               "The same number from two engines or two copies of the data, which must agree",
               "a join with Spark's output, raw JSON label files read in place, a $group pivot in MQL"),
              ("EDA", nums(23, 25),
               "Outliers, data size before and after cleaning, how reviews spread over products and subcategories",
               "FILTER aggregates, quantiles, two folders read in one query"),
              ("Serve the dashboard", nums(10, 22),
               "One group per page: Overview (KPIs by month, alerts), Category (complaints, brands, attributes, "
               "products in alert), Product (one product's months and its most helpful reviews)",
               "range joins for 1- and 6-month windows, generate_series, inputs from the page, $facet + $topN"),
              ("Chat", [],
               "Questions the pages do not cover", "MQL that DeepSeek writes for each question, run through the "
               "MCP server")]
    rows = [[[(h, 10, INK, True)] for h in ("Job", "Queries", "What they answer", "Main techniques")]]
    for job, names, what, how in groups:
        rows.append([[(job, B, MAROON, True)], [(count(names) if names else "written live", B, INK, False)],
                     [(what, B, INK, False)], [(how, B, INK, False)]])
    text(s, 66, 106, 828, 18, [[("Built for each purpose: ", 12, MAROON, True),
                                (f"{len(files)} queries: answering the questions, checking "
                                 "the data, EDA and serving each dashboard page", 12, INK, False)]])
    table(s, 66, 128, [148, 104, 318, 258], 20, 42, rows)

    # bottom left: checked, and asked twice
    box(s, 66, 366, 408, 124, "1F2933")
    text(s, 80, 374, 380, 114, [
        [("Checked: every result is compared with its source", 11.5, GOLD, True)],
        ["•", ("Each query ", 10.5, "FFFFFF", True),
         ("checks its own result, e.g. the months added up = the all-time total", 10.5, "E8E8E8", False)],
        ["•", ("Ask it twice: ", 10.5, "FFFFFF", True),
         (f"low-star rate per tier, Spark vs DuckDB: {len(q01)} rows, "
          f"{q01.diff_reviews.abs().sum() + q01.diff_low.abs().sum():.0f} differences", 10.5, "E8E8E8", False)],
        ["•", ("Ask it twice: ", 10.5, "FFFFFF", True),
         (f"complaint share per tier, MQL on Atlas vs SQL on the raw label files: {len(both)} rows, {twice:.0f} "
          "differences", 10.5, "E8E8E8", False)]], space=4)

    # bottom right: performance
    box(s, 486, 366, 408, 4, MAROON)
    box(s, 486, 370, 408, 120, LIGHT)
    text(s, 500, 376, 380, 112, [
        [("Fast: heavy work once, then read only what is needed", 11.5, MAROON, True)],
        ["•", ("Spark: ", 10.5, MAROON, True), ("turns 49M reviews into small gold tables once", 10.5, INK, False)],
        ["•", ("DuckDB: ", 10.5, MAROON, True), (f"reads only the needed columns of the Parquet files in place: "
               f"{min(secs):.1f}–{max(secs):.0f} s per query on a laptop", 10.5, INK, False)],
        ["•", ("Atlas: ", 10.5, MAROON, True), (f"indexes follow the queries: one product's low-star reviews read "
               f"{indexed} documents instead of {scan:,}", 10.5, INK, False)]], space=4)


def slide_q1(prs):
    """Q1: which complaints bad-tier products get more of than good-tier ones, and where the dashboard shows it."""
    s = page(prs, "Findings", "Q1", "Q1: bad products mostly do not work as promised")
    import run_mongo
    FIXABLE, NOT_BRAND = "2B6CB0", "B8B8B8"        # the dashboard's colors: the brand can fix / partly not the brand's
    not_brand = {"poor_value_price", "shipping_problem", "return_problem"}
    no_conclusion = {("Beauty", "container_leak"), ("Health", "inaccurate_reading")}
    q02 = run("q02")[0].df()
    q02 = q02[[(c, t) not in no_conclusion for c, t in zip(q02.category, q02.tag)]]
    rate = run("q01")[0].df().set_index(["category", "tier"]).low_star_rate
    kw = {r["tier"]: r["share"] for r in run_mongo.run("q07")[0] if r["tag"] == "bad_taste"}
    llm = run("q09")[0].df().set_index(["category", "tag"]).loc[("Health", "bad_taste")]
    top = {c: q02[q02.category == c].nlargest(8, "excess") for c in ("Beauty", "Health")}
    ex = lambda c, t: q02.set_index(["category", "tag"]).loc[(c, t)]
    other = {c: q02[(q02.category == c) & (q02.tag != "not_effective")].excess.max() for c in top}
    order = {c: q02[(q02.category == c) & q02.tag.isin(not_brand)].excess.max() for c in top}

    # left: the extra complaints, one chart per category
    text(s, 66, 108, 540, 18, [[("Extra low-star complaints per 100 reviews: bad tier minus good tier", 12, MAROON,
                                 True)]])
    for i, (name, color) in enumerate([("Brand can fix", FIXABLE), ("Partly or not the brand's", NOT_BRAND)]):
        box(s, 66 + i * 130, 133, 10, 10, color)
        text(s, 82 + i * 130, 130, 120, 16, [[(name, 10, "555555", False)]])
    for i, (c, full) in enumerate([("Beauty", "Beauty & Personal Care"), ("Health", "Health & Household")]):
        x = 66 + i * 276
        box(s, x, 152, 264, 210, LIGHT)
        text(s, x + 10, 158, 244, 16, [[(full, 11, INK, True)]])
        t = top[c]
        bar_chart(s, x + 2, 176, 258, 184, t.tag.str.replace("_", " ").str.capitalize().tolist(),
                  t.excess.tolist(), [NOT_BRAND if g in not_brand else FIXABLE for g in t.tag], fmt="0.0", size=9)

    # right: the answer, and why the complaints need an LLM
    box(s, 622, 108, 272, 254, LIGHT)
    box(s, 622, 108, 5, 254, MAROON)
    full = {"Beauty": "Beauty_and_Personal_Care", "Health": "Health_and_Household"}
    b = lambda c: f"{c} {rate[(full[c], 'bad')]:.1%} vs {rate[(full[c], 'good')]:.1%}"
    B = 9.5
    text(s, 636, 114, 250, 246, [
        [("ANSWER", 10, MAROON, True)],
        ["•", (f"Bad-tier products get about four times the low-star share of good ones: {b('Beauty')}, "
               f"{b('Health')}", B, INK, False)],
        ["•", ("Most of the gap is ", B, INK, False), ("not effective", B, MAROON, True),
         (f": {ex('Beauty', 'not_effective').excess:.1f} more per 100 reviews in Beauty, "
          f"{ex('Health', 'not_effective').excess:.1f} in Health; no other complaint adds more than "
          f"{max(other.values()):.0f}", B, INK, False)],
        ["•", (f"Shipping, returns and price add under {max(order.values()):.0f} each, so the brand can fix most "
               "of the gap", B, INK, False)],
        ["•", (f"In Beauty, good products' low-star reviews mention shipping more "
               f"({ex('Beauty', 'shipping_problem').share_good:.0%} vs {ex('Beauty', 'shipping_problem').share_bad:.0%}), "
               f"bad products' mention not effective more ({ex('Beauty', 'not_effective').share_bad:.0%} vs "
               f"{ex('Beauty', 'not_effective').share_good:.0%}), ", B, INK, False),
         ("so bad products' bad reviews are about the product itself", B, INK, True)],
        [("WHY AN LLM LABELS THE COMPLAINTS", 10, MAROON, True)],
        ["•", ("Keywords match a word, not a complaint", B, INK, False)],
        ["•", ("Bad taste tag in the Health category, bad vs good products: ", B, INK, False),
         (f"using keywords {kw['bad']:.1%} vs {kw['good']:.1%}, using DeepSeek {llm.bad:.1%} vs {llm.good:.1%}, ",
          B, INK, False), ("so only the LLM shows the gap", B, INK, True)]], space=4)

    # bottom: the parts of the dashboard that answer Q1
    text(s, 66, 372, 828, 18, [[("Find more insights on the dashboard: ", 12, MAROON, True),
                                ("complaint charts on both the Category page and the Product page", 12, INK, False)]])
    cards = [("Dashboard: Category page", [
                  "Each complaint's share of the category's low-star reviews, and how many more of it bad-tier "
                  "products get than good ones, for any month or 6-month window",
                  "The top 3 complaints of each brand with a high low-star rate and of each product in alert"]),
             ("Dashboard: Product page", [
                  "How often each complaint appears in one product's low-star reviews, against its subcategory",
                  "Its most helpful low-star reviews for each complaint, to read the reason in customers' words"])]
    for i, (name, items) in enumerate(cards):
        x = 66 + i * 420
        box(s, x, 396, 408, 94, LIGHT)
        box(s, x, 396, 4, 94, FIXABLE)
        text(s, x + 14, 402, 386, 86, [[(name, 11, INK, True)]] +
             [["•", (item, 10, INK, False)] for item in items], space=3)


def dashboard_card(s, x, y, w, h, title, items):
    """A light card naming what a dashboard page shows about the question on this slide."""
    box(s, x, y, w, h, LIGHT)
    box(s, x, y, 4, h, "2B6CB0")
    text(s, x + 14, y + 8, w - 24, h - 12, [[("Find more insights on the dashboard", 11, MAROON, True)]] +
         [p for page_name, lines_ in items for p in
          [[(page_name, 10.5, INK, True)]] + [["•", (t, 10, INK, False)] for t in lines_]], space=3)


def slide_q2(prs):
    """Q2: how much the bad and good tiers differ by attribute value, and by brand."""
    import pandas as pd
    s = page(prs, "Findings", "Q2", "Q2: bad reviews differ by attribute and brand")
    q03 = run("q03")[0].df()
    q05 = run("q05")[0].df().sort_values("times")
    known = q03[q03.value != "unknown"].copy()
    known["value"] = known.value.str.replace("acrylonitrile butadiene styrene (abs)", "ABS plastic", regex=False)
    known = known.sort_values(["bad_minus_good", "value"], ascending=False)

    def three(attribute):
        """Per category: the values with the largest, the middle and the smallest bad-minus-good gap."""
        rows = []
        for c in ("Beauty", "Health"):
            g = known[(known.category == c) & (known.attribute == attribute)]
            rows += [g.iloc[0], g.iloc[len(g) // 2], g.iloc[-1]]
        return rows

    panels = [("Item form", "item_form"), ("Material", "material")]
    picks = {}
    for i, (name, attribute) in enumerate(panels):
        x = 66 + i * 280
        box(s, x, 106, 268, 236, LIGHT)
        text(s, x + 10, 112, 248, 30, [[(name + ": ", 11, MAROON, True),
                                        ("share of its products in the bad tier minus in the good tier", 10, INK,
                                         False)]])
        picks[attribute] = rows = three(attribute)
        bar_chart(s, x + 4, 146, 260, 192, [f"{r.category}: {r.value}" for r in rows],
                  [float(r.bad_minus_good) for r in rows], [MAROON, GRAY, "2B6CB0"] * 2, fmt="+0%;-0%;0%", size=9)
    box(s, 626, 106, 268, 236, LIGHT)
    text(s, 636, 112, 248, 30, [[("Brands: ", 11, MAROON, True),
                                 ("low-star rate of the worst brand vs its subcategory", 10, INK, False)]])
    brand = q05.iloc[[0, len(q05) // 2, -1]].iloc[::-1]              # largest, middle and smallest gap
    series_chart(s, XL_CHART_TYPE.BAR_CLUSTERED, 630, 146, 260, 192,
                 [f"{r.brand}\n{r.subcat}" for r in brand.itertuples()],
                 {"Worst brand": brand.low_star_rate.tolist(), "Subcategory": brand.subcat_rate.tolist()},
                 [MAROON, GRAY], labels_on=True, top=1)
    s.shapes[-1].chart.category_axis.reverse_order = True
    s.shapes[-1].chart.value_axis.visible = False

    ends = pd.DataFrame([r for rows in picks.values() for r in rows])
    top, low = ends.nlargest(2, "bad_minus_good"), ends.nsmallest(2, "bad_minus_good")
    mid = pd.DataFrame([rows[k] for rows in picks.values() for k in (1, 4)])
    vs = lambda d: ", ".join(f"{r.value} {r.bad_share:.0%} vs {r.good_share:.0%}" for r in d.itertuples())
    n = pd.concat([top, low]).n_products
    cheap = q03[(q03.attribute == "price_band") & (q03.value == "a <$10")].set_index("category")
    B = 10.5
    text(s, 66, 352, 540, 138, [
        [("ANSWER", 10, MAROON, True)],
        ["•", (f"Some values have far more bad than good products ({vs(top)}), others far fewer ({vs(low)}), but "
               f"they cover only {n.min()}–{n.max()} products each, and the middle values are close to even "
               f"({mid.bad_minus_good.abs().max():.0%} or less)", B, INK, False)],
        ["•", ("Price barely matters: under $10, bad vs good is " +
               ", ".join(f"{cheap.bad_share[c]:.0%} vs {cheap.good_share[c]:.0%} ({c})" for c in ("Beauty", "Health")),
               B, INK, False)],
        ["•", (f"Brands differ too: in {(q05.times >= 2).sum()} of {len(q05)} subcategories the worst brand has "
               f"at least twice the subcategory's low-star rate, up to {q05.times.max():.1f} times, ", B, INK, False),
         ("so both point to products worth checking; they are associations, not causes", B, INK, True)]], space=4)
    dashboard_card(s, 626, 352, 268, 138, "", [("Category page", [
        "For a category or one subcategory, pick an attribute and compare its values: how many of their products "
        "are in the bad tier and how many of their reviews are low-star",
        "The 10 brands with the highest low-star rate, their change and top 3 complaints"])])


def slide_q3(prs):
    """Q3: does a rising low-star rate warn early: the backtest, and the products in alert now."""
    import pandas as pd
    s = page(prs, "Findings", "Q3", "Q3: a rising low-star rate warns early")
    rule = run("q06")[0].df().set_index(["category", "threshold"])
    q06, strict = rule.xs(0.10, level="threshold"), rule.xs(0.15, level="threshold")
    pct = lambda v: f"{v.min():.0%}" if f"{v.min():.0%}" == f"{v.max():.0%}" else f"{v.min():.0%}–{v.max():.0%}"
    q12 = run("q12")[0].df()
    now = q12[q12.category.isin(["Beauty_and_Personal_Care", "Health_and_Household"]) &
              (q12.year_month == "2023-03")].alert_share          # 2023-03 = the latest complete month
    q15 = run("q15")[0].df()
    q15 = q15[q15.category == "Beauty_and_Personal_Care"]
    months = [f"{y}-{m:02d}" for y, m in [(2022, k) for k in range(4, 13)] + [(2023, k) for k in range(1, 4)]]
    ranked = q15[q15.year_month.isin(months[-6:]) & q15["rank"].notna()]      # the dashboard's 6-month window
    top = ranked.loc[ranked.groupby("parent_asin").extra_low.idxmax()].nlargest(5, "extra_low")
    lines_ = {r.brand: q15[q15.parent_asin == r.parent_asin].set_index("year_month").rate_6m.reindex(months)
              for r in top.itertuples()}

    box(s, 66, 106, 340, 236, LIGHT)
    text(s, 76, 112, 320, 56, [
        [("Backtest: ", 11, MAROON, True), ("did past alerts come true?", 10.5, INK, False)],
        [("Run the rule on every past month. An alert came true if, over the next 6 months, the low-star rate stayed "
          "5+ points above the 6 months before the rise", 9, "555555", False)]], space=2)
    series_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 70, 172, 332, 166, ["Beauty", "Health"],
                 {"Months with an alert": q06.hit_rate.tolist(), "Months with no alert": q06.base_rate.tolist()},
                 [MAROON, GRAY], labels_on=True, top=1)
    box(s, 418, 106, 476, 236, LIGHT)
    text(s, 428, 112, 456, 56, [
        [("Products with the largest rise in low-star reviews", 11, MAROON, True)],
        [("Beauty, the 5 largest by 2023-03, as on the dashboard. Each point: the low-star rate over the 6 months "
          "up to that month", 9, "555555", False)]], space=2)
    colors = [MAROON, "2B6CB0", "007C89", "D69E2E", "777777"]
    chart = series_chart(s, XL_CHART_TYPE.LINE_MARKERS, 422, 160, 468, 178, months,
                         {b: [None if pd.isna(v) else float(v) for v in l] for b, l in lines_.items()}, colors, top=1)
    chart.legend.font.size = Pt(9)
    for ser in chart.plots[0].series:
        ser.marker.size = 4
        ser.format.line.width = Pt(1.75)
    ax = chart.category_axis._element                # label every third month
    for t in ("tickLblSkip", "tickMarkSkip"):
        ax.find(qn("c:noMultiLvlLbl")).addprevious(ax.makeelement(qn(f"c:{t}"), {"val": "3"}))

    B = 10.5
    text(s, 66, 352, 540, 138, [
        [("ANSWER", 10, MAROON, True)],
        ["•", ("Rule: alert when a product's low-star rate over the last 6 months is 10+ points above the 6 months "
               "before; it uses only past months, so it can run every month", B, INK, False)],
        ["•", (f"Backtested on past months, {pct(q06.hit_rate)} of alerts came true, against "
               f"{pct(q06.base_rate)} of months with no alert, ", B, INK, False),
         (f"so an alert is {q06.lift.min():.1f} times as likely to mean real trouble", B, INK, True)],
        ["•", (f"A stricter rule (15+ points) comes true more often ({pct(strict.hit_rate)}) but flags "
               f"{1 - strict.alerts.sum() / q06.alerts.sum():.0%} fewer products: fewer false alarms, more problems "
               "missed", B, INK, False)],
        ["•", (f"In 2023-03, {pct(now)} of the products the rule could judge were in alert", B, INK, False)]], space=4)
    dashboard_card(s, 626, 352, 268, 138, "", [
        ("Overview page", ["Share of each category's products in alert, month by month"]),
        ("Category and Product pages", ["The 10 products in alert with the largest rise: their 6-month rate, change "
                                        "and top 3 complaints; one product's rate and alert months"])])


def slide_conclusions(prs):
    """Did the method work, where it falls short, what to improve next, and how a brand team uses it."""
    s = page(prs, "Findings", "Conclusions", "Conclusions: method, limits, next steps and use")
    import json
    import duckdb
    import gcsfs
    data = HERE.parent / "data"
    lines = lambda f: [json.loads(l) for l in open(data / f)]
    labeled = sum(len(lines(f"labels_{c}.jsonl")) + len(lines(f"labels_extra_{c}.jsonl")) for c in ("beauty", "health"))
    f1 = lines("tag_model_metrics.json")
    unused = {("Beauty_and_Personal_Care", "container_leak"), ("Health_and_Household", "inaccurate_reading")}
    strong = sum(m["f1"] >= 0.7 for m in f1 if (m["category"], m["tag"]) not in unused)
    root = os.environ["GCS_BUCKET"].rstrip("/")
    con = duckdb.connect()
    con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))
    tagged = con.sql(f"SELECT count(*) FROM read_parquet('{root}/gold/review_tags/**/*.parquet')").fetchall()[0][0]
    rate = run("q01")[0].df().set_index(["category", "tier"]).low_star_rate
    times = [rate[(c, "bad")] / rate[(c, "good")] for c in ("Beauty_and_Personal_Care", "Health_and_Household")]
    q06 = run("q06")[0].df().set_index(["category", "threshold"]).xs(0.10, level="threshold")
    q25 = run("q25")[0].df()
    pct = lambda v: f"{v.min():.0%}" if f"{v.min():.0%}" == f"{v.max():.0%}" else f"{v.min():.0%}–{v.max():.0%}"
    B = 10.5

    # left: did the method work, and where it falls short
    box(s, 66, 106, 418, 166, LIGHT)
    box(s, 66, 106, 5, 166, MAROON)
    text(s, 82, 112, 394, 20, [[("The method worked, and each step was checked", 12, MAROON, True)]])
    text(s, 96, 136, 380, 134, [
        ["•", ("Tiers within a subcategory: ", B, INK, True),
         (f"bad-tier products get {min(times):.1f}\u2013{max(times):.1f} times the low-star share of good-tier "
          "ones, so the comparison separates products clearly", B, INK, False)],
        ["•", ("LLM, then a smaller model: ", B, INK, True),
         (f"DeepSeek labeled {labeled:,} reviews, and the Spark model it trained tagged all {tagged:,}", B, INK,
          False)],
        ["•", ("Early-warning rule: ", B, INK, True),
         (f"in the backtest, {pct(q06.hit_rate)} of alerts came true, against {pct(q06.base_rate)} of months with "
          "no alert", B, INK, False)],
        ["•", ("Checks: ", B, INK, True),
         ("key numbers match when computed two ways and against their source", B, INK, False)]], space=4)
    box(s, 66, 280, 418, 90, LIGHT)
    text(s, 82, 286, 394, 20, [[("Limits: what the results cannot say", 12, MAROON, True)]])
    text(s, 96, 308, 380, 60, [
        ["•", (f"Only {strong} of {len(f1)} complaint tags match DeepSeek well (F1 \u2265 0.7); the rest are "
               "estimates", B, INK, False)],
        ["•", (f"Only products with at least 100 reviews get a tier ({q25.share_products_100plus.min():.1%}\u2013"
               f"{q25.share_products_100plus.max():.1%} of products)", B, INK, False)],
        ["•", ("Attributes and brands go with bad reviews, but are not shown to cause them", B, INK, False)]], space=2)

    # right: the next step, as a daily pipeline
    box(s, 496, 106, 398, 264, LIGHT)
    box(s, 496, 106, 5, 264, "2B6CB0")
    text(s, 512, 112, 374, 20, [[("Next step: take in new reviews every day with streaming", 12, MAROON, True)]])
    S = 9.5
    flow = [("Land: ", "a daily job appends the new reviews and product details to Cloud Storage as JSON, one "
                       "folder per day"),
            ("Clean: ", "Spark Structured Streaming on Dataproc reads only the files it has not seen, drops "
                        "duplicate reviews, joins product details and appends to silver Parquet"),
            ("Tag: ", "the saved Spark ML model tags the new low-star reviews and appends them to gold review_tags, "
                      "with no retraining"),
            ("Update: ", "with one folder per month, only the latest month of product \u00d7 month counts is "
                         "rewritten, and alerts are recomputed only for products with new reviews"),
            ("Serve: ", "DuckDB and the dashboard read the new Parquet where it is; new low-star reviews are "
                        "added to Atlas for search and the Chat page")]
    for i, (lead, step) in enumerate(flow):
        y = 138 + i * 36
        badge(s, 512, y + 2, 18, str(i + 1), kind=MSO_SHAPE.OVAL)
        text(s, 538, y, 348, 34, [[(lead, S, "2B6CB0", True), (step, S, INK, False)]])
    box(s, 512, 320, 374, 1, "BBBBBB")
    text(s, 512, 326, 374, 42, [
        [("Cost: ", S, INK, True), ("run once a day (trigger availableNow), so the cluster starts, processes the new "
                                    "files and is deleted", S, INK, False)],
        [("Model: ", S, INK, True), ("each month DeepSeek labels a fresh sample to recheck F1, adding examples of the "
                                     "weak complaints, and the model is retrained if F1 drops", S, INK, False)]],
         space=2)

    # bottom: how a brand team uses it
    text(s, 66, 380, 828, 18, [[("How a brand team uses it: the dashboard as a regular tool", 12, MAROON, True)]])
    steps = [("Watch", "Products in alert with the largest rise, and brands getting worse"),
             ("Find the cause", "Which complaint grew, and what customers wrote"),
             ("Act", "Fixable complaints to the product team; shipping and returns to operations"),
             ("Ask", "Anything the pages do not show, on the Chat page")]
    for i, (lead, step) in enumerate(steps):
        x = 66 + i * 210
        box(s, x, 402, 198, 88, LIGHT)
        badge(s, x + 10, 410, 20, str(i + 1), kind=MSO_SHAPE.OVAL)
        text(s, x + 38, 411, 150, 18, [[(lead, 11, MAROON, True)]])
        text(s, x + 10, 436, 180, 52, [[(step, 10.5, INK, False)]])


def appendix_page(prs, number, title):
    """An appendix slide: an "APPENDIX" label instead of the breadcrumb, the title, the rule and the slide number."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    text(s, 66, 22, 828, 20, [[("APPENDIX", 13, MAROON, True)]])
    text(s, 66, 44, 828, 44, [[(f"Appendix {number}: {title}", 30, MAROON, True)]], MSO_ANCHOR.BOTTOM)
    box(s, 66, 98, 828, 1, "DDDDDD")
    text(s, 854, 508, 40, 16, [[(str(len(prs.slides)), 10, GRAY, False)]])
    return s


def appendix_architecture(prs):
    """The full pipeline: the picture of the diagram in docs/architecture.md, as wide as the page."""
    s = appendix_page(prs, 1, "full architecture flow")
    png = HERE.parent / "docs" / "figures" / "architecture.png"
    pic = s.shapes.add_picture(str(png), Pt(66), Pt(118), width=Pt(828))
    pic.top = Pt(118 + (372 - pic.height.pt) / 2)       # centered in the content band
    text(s, 66, 470, 828, 14, [[("The same diagram, with its source, is in docs/architecture.md in the repo", 10,
                                 "777777", False)]])


def appendix_storage(prs):
    """What each storage layer holds, how big it is and what one row is: raw, silver, gold in GCS; documents in Atlas."""
    s = appendix_page(prs, 2, "data storage layers")
    import duckdb
    import gcsfs
    from pymongo import MongoClient
    root = os.environ["GCS_BUCKET"].rstrip("/")
    bucket = root.replace("gs://", "")
    fs = gcsfs.GCSFileSystem(token="google_default")
    gb = lambda path: fs.du(f"{bucket}/{path}") / 1e9
    con = duckdb.connect()
    con.register_filesystem(fs)
    rows = lambda t: con.sql(f"SELECT count(*) FROM read_parquet('{root}/gold/{t}/**/*.parquet')").fetchall()[0][0]
    load = con.sql(f"SELECT * FROM read_parquet('{root}/silver/_load_stats/**/*.parquet')").df().set_index("category")
    db = MongoClient(os.environ["MONGODB_URI_READONLY"])[os.environ["MONGODB_DB"]]   # the read-only user
    st = db.command("dbStats")
    docs = {c: db[c].estimated_document_count() for c in db.list_collection_names()}
    d = run("q24")[0].df()
    main, comp = d[d.dataset == "main"], d[d.dataset == "comparison"]
    other_raw_gb = 123.2     # the comparison raw files, sized when downloaded (ingest/hf_to_gcs.sh) and deleted later
    cats = [("Beauty", "Beauty_and_Personal_Care"), ("Health", "Health_and_Household")]
    M = lambda x: f"{x / 1e6:.1f}M"

    H, B, G = 10.5, 10, "555555"                   # heading, bullet sizes; gray
    head = lambda t: [(t, H, MAROON, True)]
    bul = lambda *runs: ["•"] + [(t, B, INK, b) for t, b in runs]
    cards = [
        ("raw", f"{gb('raw'):.1f} GB", "JSON lines, as downloaded", [
            head("Reviews: one line per review"),
            *[bul((f"{c}: ", True), (f"{gb(f'raw/review_categories/{full}.jsonl'):.1f} GB, "
                                     f"{M(load.loc[full].raw_reviews)} reviews", False)) for c, full in cats],
            [("rating, title, text, user, time, helpful votes", B, G, False)],
            head("Product details: one line per product"),
            *[bul((f"{c}: ", True), (f"{gb(f'raw/meta_categories/meta_{full}.jsonl'):.1f} GB, "
                                     f"{M(load.loc[full].raw_products)} products", False)) for c, full in cats],
            [("title, store, price, categories, and nested details", B, G, False)],
            head("LLM labels"),
            bul(("DeepSeek's complaint labels for sampled low-star reviews", False))],
         f"{other_raw_gb:.1f} GB", "deleted once the gold checks passed"),
        ("silver", f"{gb('silver'):.1f} GB", "Parquet, cleaned", [
            head(f"reviews: one row per review, {M(main.reviews.sum())}"),
            bul((f"Rows without a rating or product, and {main.duplicates_removed.sum() / 1e6:.2f}M duplicates, "
                 "removed", False)),
            bul(("A review_id key, the month and the text length added", False)),
            head(f"products: one row per product, {M(main.products.sum())}"),
            bul(("Brand, subcategory, item form, scent, skin type and material pulled out of the nested details "
                 "into columns", False))],
         f"{gb('other_categories/silver'):.1f} GB", f"{comp.reviews.sum() / 1e6:.0f}M reviews, "
                                                   f"{M(comp.products.sum())} products"),
        ("gold", f"{gb('gold'):.1f} GB", "Parquet, one table per use", [
            head("product_stats: per product"),
            bul((f"{M(rows('product_stats'))} rows: low-star rate, attributes, tier", False)),
            head("product_month: product × month"),
            bul((f"{M(rows('product_month'))} rows: review and low-star counts", False)),
            head("category_month: category × month"),
            bul((f"{rows('category_month'):,} rows: totals for the Overview", False)),
            head("review_tags: per low-star review"),
            bul((f"{M(rows('review_tags'))} rows: yes/no per complaint", False)),
            head("Samples"),
            bul(("Reviews for Atlas and for the LLM", False))],
         f"{gb('other_categories/gold'):.1f} GB", "the same tables, without complaint tags"),
        ("Atlas", f"{(st['dataSize'] + st['indexSize']) / 2 ** 20:.0f} MB", "of the 512 MB free tier", [
            head("products, reviews"),
            bul((f"{docs['products']:,} sampled products", False)),
            bul((f"{docs['reviews'] / 1e3:.0f}k reviews: the 10 most helpful per product and star rating", False)),
            head("review_labels"),
            bul((f"{docs['review_labels']:,} LLM labels with quotes", False)),
            head("Complaint summaries"),
            bul((f"product_tags {docs['product_tags'] / 1e3:.0f}k, brand_tags {docs['brand_tags'] / 1e3:.0f}k, "
                 f"month_category_tags {docs['month_category_tags']}", False)),
            bul((f"tag_info: the {docs['tag_info']} complaint types and how well each is measured", False))],
         None, None)]

    text(s, 66, 106, 616, 14, [[("CLOUD STORAGE (GCP): FILES", 9, MAROON, True)]])
    text(s, 702, 106, 192, 14, [[("MONGODB ATLAS: DOCUMENTS", 9, MAROON, True)]])
    for i, (name, size, kind, paras, osize, oline) in enumerate(cards):
        x = 66 + i * 212
        box(s, x, 124, 192, 4, "A3AAB3")
        box(s, x, 128, 192, 362, LIGHT)
        text(s, x + 12, 134, 170, 40, [[(name + "  ", 15, INK, True), (size, 18, MAROON, True)],
                                       [(kind, 9.5, G, False)]], space=1)
        box(s, x + 12, 176, 168, 1, "DDDDDD")
        text(s, x + 12, 182, 170, 256, paras, space=4)
        if i < 3:
            arrow(s, (x, 128, 192, 362), (x + 212, 128, 192, 362))
        if osize:
            box(s, x + 12, 444, 168, 1, "BBBBBB")
            text(s, x + 12, 450, 170, 36, [[("8 comparison categories: ", 9.5, INK, True), (osize, 9.5, MAROON, True)],
                                           [(oline, 9, G, False)]], space=1)

def appendix_model(prs):
    """The tagging model scored against DeepSeek's labels on held-out reviews: a confusion matrix per complaint."""
    s = appendix_page(prs, 3, "the tagging model against DeepSeek's labels")
    import json
    data = HERE.parent / "data"
    lines = lambda f: [json.loads(l) for l in open(data / f)]
    import pandas as pd
    m = pd.DataFrame(lines("tag_model_metrics.json"))
    tested, trained = {}, {}                       # test set = the first 100 label-sample reviews per tier
    for c, k in [("Beauty_and_Personal_Care", "beauty"), ("Health_and_Household", "health")]:
        labeled = lines(f"labels_{k}.jsonl") + lines(f"labels_extra_{k}.jsonl")
        tiers = [r["tier"] for r in labeled if r.get("split") == "label"]
        tested[c] = sum(min(100, tiers.count(t)) for t in set(tiers))
        trained[c] = len(labeled) - tested[c]      # every other labeled review trains the model
    m["tp"] = m.test_hit
    m["fp"] = m.test_said - m.test_hit
    m["fn"] = m.test_true - m.test_hit
    m["tn"] = m.category.map(tested) - m.test_true - m.fp
    unused = {("Beauty_and_Personal_Care", "container_leak"), ("Health_and_Household", "inaccurate_reading")}
    leak, reading = (m.set_index(["category", "tag"]).loc[k] for k in sorted(unused))

    text(s, 66, 106, 828, 80, [
        ["•", ("Training: ", 10.5, MAROON, True), (f"{sum(trained.values()):,} reviews labeled by DeepSeek (Beauty "
               f"{trained['Beauty_and_Personal_Care']:,}, Health {trained['Health_and_Household']:,}): every labeled "
               "review except the test set", 10.5, INK, False)],
        ["•", ("Test: ", 10.5, MAROON, True), (f"{tested['Beauty_and_Personal_Care']} labeled reviews per category "
               "(100 per tier) that the model never saw in training; DeepSeek's label counts as the truth", 10.5, INK,
               False)],
        ["•", ("Per complaint: ", 10.5, MAROON, True), ("TP = both say yes, FP = only the model, FN = only DeepSeek, "
               "TN = both say no. Precision = TP / (TP + FP), recall = TP / (TP + FN), F1 = their harmonic mean",
               10.5, INK, False)],
        ["•", ("How it is used: ", 10.5, MAROON, True), (f"F1 ≥ 0.7 (maroon) is used as measured; below 0.7 gives an "
               f"estimate or a direction. Gray = not reported: Beauty container leak (F1 {leak.f1:.2f}), Health "
               f"inaccurate reading (only {int(reading.test_true)} cases in the test)", 10.5, INK, False)]], space=3)
    head = [[(h, 8.5, INK, True)] for h in ("Complaint", "TP", "FP", "FN", "TN", "Precision", "Recall", "F1")]
    for i, (c, name) in enumerate([("Beauty_and_Personal_Care", "Beauty & Personal Care"),
                                   ("Health_and_Household", "Health & Household")]):
        x = 66 + i * 450
        t = m[m.category == c].sort_values("f1", ascending=False)
        text(s, x, 192, 378, 16, [[(name, 11, INK, True)]])
        rows = [head]
        for r in t.itertuples():
            off = (c, r.tag) in unused
            ink = "999999" if off else INK
            f1c = "999999" if off else (MAROON if r.f1 >= 0.7 else INK)
            rows.append([[(r.tag.replace("_", " ").capitalize(), 9, ink, False)]] +
                        [[(f"{v:,}", 9, ink, False)] for v in (r.tp, r.fp, r.fn, r.tn)] +
                        [[(f"{v:.2f}", 9, ink, False)] for v in (r.precision, r.recall)] +
                        [[(f"{r.f1:.2f}", 9, f1c, r.f1 >= 0.7 and not off)]])
        table(s, x, 210, [104, 34, 30, 30, 34, 56, 46, 38], 18, 18, rows, margin=4)


if __name__ == "__main__":
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(960), Pt(540)
    title_slide(prs)
    slide_problem(prs)
    slide_questions(prs)
    slide_data(prs)
    slide_architecture(prs)
    slide_eda_shape(prs)
    slide_eda_quality(prs)
    slide_ai(prs)
    slide_queries(prs)
    slide_q1(prs)
    slide_q2(prs)
    slide_q3(prs)
    slide_conclusions(prs)
    appendix_architecture(prs)                     # appendix slides stay last
    appendix_storage(prs)
    appendix_model(prs)
    out = HERE / "why_bad_reviews.pptx"
    prs.save(out)
    print(f"saved {out.relative_to(HERE.parent)}, {len(prs.slides)} slide(s)")
