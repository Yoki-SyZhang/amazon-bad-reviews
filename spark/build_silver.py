# ② Spark, step 1 of 4: raw JSONL -> silver Parquet (cleaned facts, one folder per category).
#
# Reads   raw/review_categories/<CAT>.jsonl, raw/meta_categories/meta_<CAT>.jsonl
# Writes  silver/reviews     one row = one review,  key review_id
#         silver/products    one row = one product, key (category, parent_asin)
#         silver/_load_stats  one row = one category: row counts before/after cleaning
#
# Dataproc:
#   gcloud dataproc jobs submit pyspark build_silver.py --cluster=CLUSTER --region=REGION -- \
#       --bucket gs://BUCKET --cats Beauty_and_Personal_Care,Health_and_Household
import argparse
import time

from pyspark.sql import SparkSession, functions as F, types as T

p = argparse.ArgumentParser()
p.add_argument("--bucket", required=True)   # gs://BUCKET (or a local folder for a test run)
p.add_argument("--cats", required=True)     # comma-separated category names
a = p.parse_args()

spark = (SparkSession.builder.appName("build_silver")
         .config("spark.sql.session.timeZone", "UTC")   # same months on any machine (Dataproc is UTC already)
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")
t0 = time.time()
log = lambda msg: print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)

# Give the schema up front: Spark then skips the slow pass that guesses it, and only parses these fields.
S = T.StringType()
REVIEW = T.StructType([
    T.StructField("rating", T.DoubleType()), T.StructField("title", S), T.StructField("text", S),
    T.StructField("asin", S), T.StructField("parent_asin", S), T.StructField("user_id", S),
    T.StructField("timestamp", T.LongType()), T.StructField("helpful_vote", T.LongType()),
    T.StructField("verified_purchase", T.BooleanType())])           # images: not needed, not read
# details has keys that differ only by case ("Brand" / "brand"), which breaks a struct; read it as a map
META = T.StructType([
    T.StructField("parent_asin", S), T.StructField("title", S), T.StructField("main_category", S),
    T.StructField("store", S), T.StructField("price", S),
    T.StructField("average_rating", T.DoubleType()), T.StructField("rating_number", T.LongType()),
    T.StructField("categories", T.ArrayType(S)), T.StructField("details", T.MapType(S, S))])

stats = []
for cat in a.cats.split(","):
    raw_rv = spark.read.schema(REVIEW).json(f"{a.bucket}/raw/review_categories/{cat}.jsonl")
    raw_mt = spark.read.schema(META).json(f"{a.bucket}/raw/meta_categories/meta_{cat}.jsonl")

    # ---- reviews: drop unusable rows, drop exact duplicates, add derived columns
    ok = F.col("rating").isNotNull() & F.col("parent_asin").isNotNull()
    rv = (raw_rv.filter(ok)
          .dropDuplicates(["user_id", "asin", "timestamp"])          # same user, same item, same moment
          .withColumn("review_id", F.xxhash64("user_id", "asin", "timestamp"))   # one short key to join on
          .withColumn("ts", (F.col("timestamp") / 1000).cast("timestamp"))      # ms since 1970 -> time
          .withColumn("year_month", F.date_format("ts", "yyyy-MM"))
          .withColumn("text_len", F.length(F.coalesce("text", F.lit("")))))
    rv.write.mode("overwrite").parquet(f"{a.bucket}/silver/reviews/category={cat}")
    log(f"{cat}: silver/reviews written")

    # ---- products: one row per parent_asin, pull the attributes we compare on out of details.
    # Keys come in several spellings ("Skin Type" / "Skin type"), so look them up ignoring case.
    def detail(key):
        hits = F.map_filter("details", lambda k, v: F.lower(k) == key.lower())
        return F.try_element_at(F.map_values(hits), F.lit(1))   # null if the key is absent

    mt = (raw_mt.filter(F.col("parent_asin").isNotNull())
          .dropDuplicates(["parent_asin"])
          .select("parent_asin", "title", "main_category", "store",
                  F.col("price").cast("double").alias("price"),          # text like "None" becomes null
                  "average_rating", "rating_number", "categories", "details",
                  F.coalesce(F.try_element_at("categories", F.lit(2)), F.lit("Unknown")).alias("subcat"),
                  F.coalesce(detail("Brand"), F.col("store")).alias("brand"),
                  detail("Item Form").alias("item_form"), detail("Scent").alias("scent"),
                  detail("Skin Type").alias("skin_type"), detail("Material").alias("material")))
    mt.write.mode("overwrite").parquet(f"{a.bucket}/silver/products/category={cat}")
    log(f"{cat}: silver/products written")

    # ---- counts for the data-quality table (re-read the small Parquet, not the raw JSON, where possible)
    raw = raw_rv.agg(F.count("*").alias("n"), F.sum((~ok).cast("int")).alias("bad")).first()
    sv = spark.read.parquet(f"{a.bucket}/silver/reviews/category={cat}")
    n_silver, n_ids = sv.count(), sv.select("review_id").distinct().count()
    stats.append(dict(category=cat, raw_reviews=raw.n, dropped_null=raw.bad,
                      duplicates_removed=raw.n - raw.bad - n_silver, silver_reviews=n_silver,
                      review_id_unique=(n_ids == n_silver),
                      raw_products=raw_mt.count(),
                      silver_products=spark.read.parquet(f"{a.bucket}/silver/products/category={cat}").count()))
    log(f"{cat}: {stats[-1]}")

spark.createDataFrame(stats).coalesce(1).write.mode("overwrite").parquet(f"{a.bucket}/silver/_load_stats")
log("done")
spark.stop()
