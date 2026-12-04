# ② Spark, step 4 of 4: pick the low-star reviews that DeepSeek will read (⑤ AI step).
#
# Two samples that never overlap:
#   discovery  ~2,460 reviews (1,000 per category + at least 40 per tier_group)
#              -> find the complaint types; later also labeled, only as extra training data for the Spark classifier
#   label      3,000 reviews (500 per category x tier, in proportion within each) -> label, answer Q1
# The tags are found on one set and measured on another, so the shares in Q1 are not tuned to the data they report.
#
# Reads   gold/product_stats, silver/reviews, silver/products
# Writes  gold/label_sample   JSONL, one line = one review (small: a few MB), with the product's name so the labeler
#                             knows what "it" is (title = the review's title, product_title = the product's)
import argparse

from pyspark.sql import SparkSession, Window, functions as F

p = argparse.ArgumentParser()
p.add_argument("--bucket", required=True)
p.add_argument("--n-discovery", type=int, default=1000)  # per category
p.add_argument("--min-per-group", type=int, default=40)  # discovery floor per tier_group (small subcategories)
p.add_argument("--n-label", type=int, default=500)       # per category x tier
p.add_argument("--per-product", type=int, default=3)     # max reviews from one product, over both samples
p.add_argument("--min-chars", type=int, default=20)      # shorter text has nothing to label ("Bad", "")
p.add_argument("--max-chars", type=int, default=2000)    # cut very long reviews to cap DeepSeek cost
p.add_argument("--max-title-chars", type=int, default=200)  # product titles are often keyword-stuffed; the start says what it is
p.add_argument("--seed", type=int, default=32030)
a = p.parse_args()

spark = (SparkSession.builder.appName("build_label_sample")
         .config("spark.sql.session.timeZone", "UTC")   # same months on any machine (Dataproc is UTC already)
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

# Pool: low-star reviews with real text, from products that have a tier (>= 100 reviews)
tiers = (spark.read.parquet(f"{a.bucket}/gold/product_stats").filter("tier is not null")
         .select("category", "parent_asin", "subcat", "tier_group", "tier"))
pool = (spark.read.parquet(f"{a.bucket}/silver/reviews")
        .filter((F.col("rating") <= 2) & (F.col("text_len") >= a.min_chars))
        .join(tiers, ["category", "parent_asin"])
        # A hash of (review_id, seed) is a random-looking but fixed order: the same sample on every run and any cluster.
        # (F.rand(seed) can change when the data is split into partitions differently.)
        .withColumn("r", F.xxhash64("review_id", F.lit(a.seed))))

# At most N reviews per product, so a few huge products cannot fill the sample
pool = (pool.withColumn("k", F.row_number().over(Window.partitionBy("category", "parent_asin").orderBy("r")))
        .filter(F.col("k") <= a.per_product))

def first(by, n):   # the first n reviews in hash order within each group
    w = Window.partitionBy(*by).orderBy("r")
    return pool.withColumn("k", F.row_number().over(w)).filter(F.col("k") <= n).drop("k")

# Discovery: first n per category in hash order (in proportion to low-star reviews), plus the first m of every
# tier_group, so small subcategories (Men's Grooming, Vision, ...) still have examples. Big groups gain nothing:
# their first m are already inside the first n of the category, so this only tops up the small ones.
disc = (first(["category"], a.n_discovery).unionByName(first(["category", "tier_group"], a.min_per_group))
        .dropDuplicates(["review_id"]).withColumn("split", F.lit("discovery")))

# Label: from what is left, first n per category x tier
label = (pool.join(disc.select("review_id"), "review_id", "left_anti")
         .withColumn("k", F.row_number().over(Window.partitionBy("category", "tier").orderBy("r")))
         .filter(F.col("k") <= a.n_label).withColumn("split", F.lit("label")))

cols = [F.col("review_id").cast("string").alias("review_id"),   # as text: JSON readers can round 64-bit numbers
        "split", "category", "subcat", "tier_group", "tier", "parent_asin", "rating", "year_month",
        "helpful_vote", "title", F.substring("text", 1, a.max_chars).alias("text")]
sample = disc.select(*cols).unionByName(label.select(*cols))

# Product name and the last two levels of its category path ("Eyes > Eyeshadow"). Joined after sampling, so the
# sample itself does not change and Spark only looks up ~5,500 rows. Left join: no review is lost.
products = (spark.read.parquet(f"{a.bucket}/silver/products")
            .select("category", "parent_asin",
                    F.substring("title", 1, a.max_title_chars).alias("product_title"),
                    F.concat_ws(" > ", F.expr("slice(categories, greatest(size(categories) - 1, 1), 2)")).alias("product_path")))
sample = sample.join(products, ["category", "parent_asin"], "left")
sample.coalesce(1).write.mode("overwrite").json(f"{a.bucket}/gold/label_sample")

s = spark.read.json(f"{a.bucket}/gold/label_sample")
s.groupBy("split", "category", "tier").count().orderBy("split", "category", "tier").show(20, truncate=False)
print("distinct review_id:", s.select("review_id").distinct().count(), "of", s.count())
print("rows without a product title:", s.filter(F.col("product_title").isNull() | (F.col("product_title") == "")).count())
# smallest tier_groups in discovery: each should have >= min-per-group (fewer only if the group has fewer reviews)
s.filter("split = 'discovery'").groupBy("category", "tier_group").count().orderBy("count").show(8, truncate=False)
spark.stop()
