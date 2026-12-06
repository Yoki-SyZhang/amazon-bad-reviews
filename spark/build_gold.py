# ② Spark, step 2 of 4: silver -> gold (aggregated tables that answer the questions).
#
# Reads   silver/reviews, silver/products, silver/_load_stats
# Writes  gold/product_stats    one row = one product: low-star rate, attributes, tier
#         gold/tier_cuts        one row = tier group x tier: how many products, rate range
#         gold/product_month    one row = qualified product x month (for Q3)
#         gold/eda_rating       one row = category x star rating
#         gold/eda_yearly       one row = category x year
#         gold/category_month   one row = category x month, all products (dashboard overview)
#         gold/_run_summary     one row = category: data-quality numbers
#         gold/_checks          totals that must agree, plus ask-it-twice side A
import argparse
import time

from pyspark.sql import SparkSession, Window, functions as F

p = argparse.ArgumentParser()
p.add_argument("--bucket", required=True)
p.add_argument("--min-reviews", type=int, default=100)  # a product needs this many reviews to get a tier
p.add_argument("--min-group", type=int, default=30)     # a subcategory needs this many such products to be its own group
a = p.parse_args()

spark = (SparkSession.builder.appName("build_gold")
         .config("spark.sql.session.timeZone", "UTC")   # same months on any machine (Dataproc is UTC already)
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")
t0 = time.time()
log = lambda msg: print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)
out = lambda df, name: df.write.mode("overwrite").parquet(f"{a.bucket}/gold/{name}")

rv = spark.read.parquet(f"{a.bucket}/silver/reviews")     # Parquet: each step reads only the columns it uses
mt = spark.read.parquet(f"{a.bucket}/silver/products")
low = (F.col("rating") <= 2).cast("int")                   # low-star = 1 or 2 stars

# ---- EDA helper tables: scan 49M rows once here, so charts read a few dozen rows later
out(rv.groupBy("category", "rating").count().coalesce(1), "eda_rating")
out(rv.groupBy("category", F.year("ts").alias("year"))
      .agg(F.count("*").alias("n_reviews"), F.sum(low).alias("n_low")).coalesce(1), "eda_yearly")
# category_month: every product (product_month below keeps only products with enough reviews)
out(rv.groupBy("category", "year_month")
      .agg(F.count("*").alias("n_reviews"), F.sum(low).alias("n_low")).coalesce(1), "category_month")
cm = spark.read.parquet(f"{a.bucket}/gold/category_month")
log("eda tables written")

# ---- product_stats: one row per product
stats = (rv.groupBy("category", "parent_asin").agg(
            F.count("*").alias("n_reviews"), F.sum(low).alias("n_low"), F.avg("rating").alias("avg_rating"),
            F.avg(F.col("verified_purchase").cast("int")).alias("verified_share"),
            F.min("ts").alias("first_review"), F.max("ts").alias("last_review"))
         .withColumn("low_star_rate", F.col("n_low") / F.col("n_reviews")))
ps = (stats.join(mt.select("category", "parent_asin", "title", "subcat", "store", "brand", "price",
                           "item_form", "scent", "skin_type", "material"), ["category", "parent_asin"], "left")
      .withColumn("subcat", F.coalesce("subcat", F.lit("Unknown")))
      .withColumn("price_band", F.when(F.col("price").isNull(), "unknown")    # ~60% missing: keep, label it
                  .when(F.col("price") < 10, "a <$10").when(F.col("price") < 20, "b $10-20")
                  .when(F.col("price") < 40, "c $20-40").otherwise("d $40+"))
      .withColumn("qualified", F.col("n_reviews") >= a.min_reviews))

# Tiers: compare a product only with products of the same kind (same category + subcategory).
# Subcategories with too few qualified products are pooled into one group per category.
groups = (ps.filter("qualified").groupBy("category", "subcat").count()
          .withColumn("tier_group", F.when(F.col("count") >= a.min_group, F.col("subcat"))
                      .otherwise(F.lit("_pooled_small_subcats"))).drop("count"))
w = Window.partitionBy("category", "tier_group").orderBy("low_star_rate", "parent_asin")
tiers = (ps.filter("qualified").join(groups, ["category", "subcat"])
         .withColumn("tier", F.element_at(F.array(F.lit("good"), F.lit("mid"), F.lit("bad")), F.ntile(3).over(w)))
         .select("category", "parent_asin", "tier_group", "tier"))
out(ps.join(tiers, ["category", "parent_asin"], "left"), "product_stats")
ps = spark.read.parquet(f"{a.bucket}/gold/product_stats")
log("product_stats written")

out(ps.filter("tier is not null").groupBy("category", "tier_group", "tier")
      .agg(F.count("*").alias("n_products"), F.min("low_star_rate").alias("min_rate"),
           F.max("low_star_rate").alias("max_rate")).coalesce(1), "tier_cuts")

# ---- product_month: qualified products only (Q3 trends need enough reviews per product)
q = ps.filter("qualified").select("category", "parent_asin", "tier")
pm = (rv.join(q, ["category", "parent_asin"]).groupBy("category", "parent_asin", "tier", "year_month")
        .agg(F.count("*").alias("n_reviews"), F.sum(low).alias("n_low"), F.avg("rating").alias("avg_rating")))
out(pm, "product_month")
pm = spark.read.parquet(f"{a.bucket}/gold/product_month")
log("product_month written")

# ---- _run_summary: row counts from build_silver + missing values + reviews that match no product
missing = lambda c: F.avg(F.col(c).isNull().cast("int")).alias(f"{c}_missing")
summary = (spark.read.parquet(f"{a.bucket}/silver/_load_stats")
           .join(rv.groupBy("category").agg(F.sum((F.col("text_len") == 0).cast("int")).alias("empty_text"),
                                            F.min("ts").alias("first_review"), F.max("ts").alias("last_review")), "category")
           .join(mt.groupBy("category").agg(*[missing(c) for c in ["price", "store", "item_form", "scent"]]), "category")
           .join(rv.join(mt, ["category", "parent_asin"], "left_anti")      # reviews whose product is not in meta
                 .groupBy("category").agg(F.count("*").alias("reviews_without_meta")), "category", "left")
           .fillna(0, ["reviews_without_meta"]))
out(summary.coalesce(1), "_run_summary")

# ---- checks: totals that must agree; ask-it-twice side A (side B is the same number from product_month in DuckDB)
n = lambda df, expr: df.agg(expr).first()[0]
checks = [("sum product_stats.n_reviews = silver rows", n(ps, F.sum("n_reviews")), rv.count()),
          ("sum category_month.n_reviews = silver rows", n(cm, F.sum("n_reviews")), rv.count()),
          ("sum product_month.n_reviews = reviews of qualified products",
           n(pm, F.sum("n_reviews")), n(ps.filter("qualified"), F.sum("n_reviews"))),
          ("every qualified product has a tier", n(ps.filter("qualified and tier is not null"), F.count("*")),
           n(ps.filter("qualified"), F.count("*")))]
out(spark.createDataFrame([(c, int(l), int(r), l == r) for c, l, r in checks], "check string, left long, right long, ok boolean")
    .coalesce(1), "_checks")
out(rv.join(q, ["category", "parent_asin"]).groupBy("category", "tier")
      .agg(F.count("*").alias("n_reviews"), F.sum(low).alias("n_low"))
      .withColumn("low_star_rate", F.col("n_low") / F.col("n_reviews")).coalesce(1), "_ask_twice_spark")
for c, l, r in checks:
    log(f"{'OK ' if l == r else 'BAD'} {c}: {l:,} vs {r:,}")
log("done")
spark.stop()
