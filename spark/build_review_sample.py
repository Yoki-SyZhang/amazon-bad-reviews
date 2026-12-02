# ② Spark, step 3 of 4: the subset that goes into MongoDB Atlas (④).
#
# Atlas M0 is capped at 512 MB (data + indexes), so only a sample fits; the full data stays in GCS Parquet.
#   products  n per category x tier, chosen in a fixed hash order       -> one document per product
#   reviews   for those products, per star rating the k most helpful    -> one document per review
# Taking every star rating (not only 1-2 stars) lets the dashboard show a product's whole picture,
# and lets Atlas Search compare how often a word appears in low-star vs high-star reviews.
#
# Reads   gold/product_stats, silver/products, silver/reviews
# Writes  gold/review_sample/products   JSON lines, nested fields kept (details, categories)
#         gold/review_sample/reviews    JSON lines
import argparse

from pyspark.sql import SparkSession, Window, functions as F

p = argparse.ArgumentParser()
p.add_argument("--bucket", required=True)
p.add_argument("--n-products", type=int, default=1700)  # per category x tier -> 2 x 3 x 1,700 = 10,200 products
p.add_argument("--per-star", type=int, default=10)      # reviews per product per star rating (lower it if Atlas is too full)
p.add_argument("--seed", type=int, default=32030)
a = p.parse_args()

spark = (SparkSession.builder.appName("build_review_sample")
         .config("spark.sql.session.timeZone", "UTC")   # same months on any machine (Dataproc is UTC already)
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")
out = f"{a.bucket}/gold/review_sample"

# ---- products: same fixed hash order idea as build_label_sample (reproducible on any cluster)
ps = spark.read.parquet(f"{a.bucket}/gold/product_stats").filter("tier is not null")
w = Window.partitionBy("category", "tier").orderBy(F.xxhash64("parent_asin", F.lit(a.seed)))
picked = ps.withColumn("k", F.row_number().over(w)).filter(F.col("k") <= a.n_products).drop("k")

nested = spark.read.parquet(f"{a.bucket}/silver/products").select("category", "parent_asin", "categories", "details")
products = (picked.join(nested, ["category", "parent_asin"], "left")
            .select(F.col("parent_asin").alias("_id"),          # Mongo's primary key: one document per product
                    "category", "subcat", "tier_group", "tier", "title", "brand", "store", "price", "price_band",
                    "item_form", "scent", "skin_type", "material",
                    "n_reviews", "n_low", "low_star_rate", "avg_rating", "first_review", "last_review",
                    "categories", "details"))
products.coalesce(1).write.mode("overwrite").json(f"{out}/products")

# ---- reviews: per product and star rating, the most helpful ones (ties broken by the fixed hash)
rv = spark.read.parquet(f"{a.bucket}/silver/reviews").join(
    picked.select("category", "parent_asin", "tier"), ["category", "parent_asin"])
w2 = Window.partitionBy("parent_asin", "rating").orderBy(F.desc("helpful_vote"), F.xxhash64("review_id", F.lit(a.seed)))
reviews = (rv.withColumn("k", F.row_number().over(w2)).filter(F.col("k") <= a.per_star)
           .select(F.col("review_id").cast("string").alias("_id"),   # text: JSON readers can round 64-bit numbers
                   "parent_asin", "asin", "category", "tier", "rating", "title", "text",
                   "helpful_vote", "verified_purchase", "ts", "year_month"))
reviews.coalesce(4).write.mode("overwrite").json(f"{out}/reviews")

# ---- size check before loading into Atlas
r = spark.read.json(f"{out}/reviews")
# Count products as text lines: reading them back as JSON would fail, because details has keys that
# differ only by case ("Assembly Required" / "assembly required") and Spark column names ignore case.
print("products:", spark.read.text(f"{out}/products").count())
r.groupBy("category", "tier").agg(F.count("*").alias("reviews"),
                                  F.sum((F.col("rating") <= 2).cast("int")).alias("low_star"),
                                  F.round(F.avg(F.length("text"))).alias("avg_text_chars")).orderBy("category", "tier").show()
spark.stop()
