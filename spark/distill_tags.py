# ⑤ AI step, distillation: teach a cheap Spark ML model the DeepSeek labels, then tag every low-star review.
#
# DeepSeek labeled 10,461 reviews; all ~9M low-star reviews would cost too much and take too long. For each category
# and each tag a logistic regression learns "does this review make this complaint?" (decisions #22, #23).
#   Input text  product title + review title + review text: what DeepSeek saw (cut to the same lengths)
#   Features    TF-IDF of words that appear in >= 3 training reviews (a few thousand), each review scaled to length 1
#   Classifier  positives weighted up to balance the classes; penalty and yes/no threshold per tag were chosen by
#               5-fold cross-validation in labeling/compare_classifiers.py (method "words"), read from its output
#   Test set    first 100 label reviews per category x tier by md5(review_id + seed): the same 600 as the local
#               comparison, so Spark's F1 can be checked against scikit-learn's. Extra reviews only ever train.
# Two runs:
#   default   train on everything but the test set, write test metrics next to the local F1
#   --score   retrain on all labels (saved to models/distill_tags), tag every low-star review, write gold/review_tags
#
# Reads   gold/label_sample; <labels>/: labels_{beauty,health}.jsonl, label_extra.jsonl, labels_extra_{beauty,health}.jsonl,
#         classifier_comparison_extra.json (uploaded from data/); --score: silver/reviews, silver/products, gold/product_stats
# Writes  gold/tag_model_metrics   one row per category x tag: test positives, precision, recall, F1, local F1
#         models/distill_tags/<beauty|health>/   featurizer + one model per tag (--score)
#         gold/review_tags         one row per low-star review, one 0/1 column per tag (--score)
import argparse

from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.classification import LogisticRegression, LogisticRegressionModel
from pyspark.ml.feature import IDF, CountVectorizer, Normalizer, RegexTokenizer
from pyspark.sql import SparkSession, Window, functions as F

p = argparse.ArgumentParser()
p.add_argument("--bucket", required=True)
p.add_argument("--labels", help="folder with the files uploaded from data/ (default <bucket>/raw/deepseek_labels)")
p.add_argument("--score", action="store_true", help="retrain on all labels and tag every low-star review")
p.add_argument("--method", default="words")              # which row of the local comparison to take C, threshold from
p.add_argument("--min-docs", type=int, default=3)         # a word must appear in this many training reviews
p.add_argument("--test-per-cell", type=int, default=100)
p.add_argument("--max-chars", type=int, default=2000)
p.add_argument("--max-title-chars", type=int, default=200)
p.add_argument("--seed", default="32030")
a = p.parse_args()
L = a.labels or f"{a.bucket}/raw/deepseek_labels"
CATS = {"Beauty_and_Personal_Care": "beauty", "Health_and_Household": "health"}
TEXT = ["review_id", "split", "category", "tier", "title", "text", "product_title"]

spark = SparkSession.builder.appName("distill_tags").config("spark.sql.session.timeZone", "UTC").getOrCreate()
spark.sparkContext.setLogLevel("WARN")

def with_doc(df):   # the text the model reads; concat_ws skips nulls
    return df.withColumn("doc", F.concat_ws(" ", F.substring("product_title", 1, a.max_title_chars), "title",
                                            F.substring("text", 1, a.max_chars)))

def fit(train, tags, chosen):
    """Featurizer fitted on the training text, then one weighted LR per tag with the locally chosen C and threshold."""
    feat = Pipeline(stages=[
        RegexTokenizer(inputCol="doc", outputCol="words", pattern="\\w\\w+", gaps=False),  # like scikit-learn's default
        CountVectorizer(inputCol="words", outputCol="tf", minDF=a.min_docs),
        IDF(inputCol="tf", outputCol="tfidf"),
        Normalizer(inputCol="tfidf", outputCol="features", p=2.0)]).fit(train)
    x = feat.transform(train).select("features", *tags).cache()
    n, models = x.count(), {}
    print(f"  vocabulary {len(feat.stages[1].vocabulary):,} words, {n:,} training reviews")
    for t in tags:
        pos = x.filter(F.col(t) == 1).count()
        w_pos, w_neg = n / (2 * pos), n / (2 * (n - pos))          # same as scikit-learn's class_weight="balanced"
        C, thr = chosen[t]
        # scikit-learn minimizes ||w||²/2 + C·Σ weight·loss; Spark minimizes Σ weight·loss / Σ weight + regParam·||w||²/2.
        # With balanced weights Σ weight = n, so the same model needs regParam = 1 / (C·n).
        models[t] = LogisticRegression(featuresCol="features", labelCol=t, weightCol="w", regParam=1 / (C * n),
                                       standardization=False, threshold=thr, maxIter=200,
                                       predictionCol=f"hat_{t}", probabilityCol=f"prob_{t}", rawPredictionCol=f"raw_{t}"
                                       ).fit(x.withColumn("w", F.when(F.col(t) == 1, w_pos).otherwise(w_neg)))
    x.unpersist()
    return feat, models

def predict(feat, models, df):
    out = feat.transform(df)
    for t, m in models.items():
        out = m.transform(out).withColumn(f"hat_{t}", F.col(f"hat_{t}").cast("int")).drop(f"prob_{t}", f"raw_{t}")
    return out

local = spark.read.json(f"{L}/classifier_comparison_extra.json", multiLine=True).filter(F.col("method") == a.method)
sample = (spark.read.json(f"{a.bucket}/gold/label_sample").select(*TEXT)
          .unionByName(spark.read.json(f"{L}/label_extra.jsonl").select(*TEXT)))
metrics, scored = [], []
for cat, short in CATS.items():
    # only id + tags: the other fields (dropped quotes) have a different shape in each file
    lab = (spark.read.json(f"{L}/labels_{short}.jsonl").select("review_id", "tags")
           .unionByName(spark.read.json(f"{L}/labels_extra_{short}.jsonl").select("review_id", "tags")))
    tags = [t for t in lab.schema["tags"].dataType.names if t != "other"]   # tag list comes from the label files
    chosen = {r["tag"]: (r["C"], r["threshold"]) for r in local.filter(F.col("category") == cat).collect()}
    lab = lab.select("review_id", *[F.col(f"tags.{t}").isNotNull().cast("double").alias(t) for t in tags])
    d = with_doc(sample.filter(F.col("category") == cat).join(lab, "review_id"))
    w = Window.partitionBy("split", "tier").orderBy(F.md5(F.concat("review_id", F.lit(a.seed))))
    d = d.withColumn("test", (F.col("split") == "label") & (F.row_number().over(w) <= a.test_per_cell)).coalesce(2).cache()
    print(f"{cat}: {d.count():,} labeled reviews, {d.filter('test').count():,} for testing, tags: {tags}")

    if not a.score:
        feat, models = fit(d.filter(~F.col("test")), tags, chosen)
        pred = predict(feat, models, d.filter("test"))
        sums = pred.agg(*[F.sum(c).alias(f"{k}_{t}") for t in tags
                          for k, c in [("tp", F.col(t) * F.col(f"hat_{t}")), ("true", F.col(t)), ("said", F.col(f"hat_{t}"))]]).first()
        f1_local = {r["tag"]: r["f1"] for r in local.filter(F.col("category") == cat).collect()}
        for t in tags:
            tp, true, said = (int(sums[f"{k}_{t}"]) for k in ["tp", "true", "said"])
            prec, rec = tp / said if said else 0.0, tp / true if true else 0.0
            metrics.append((cat, t, true, said, tp, prec, rec, 2 * prec * rec / (prec + rec) if tp else 0.0, f1_local[t]))
        continue

    # Final model on every labeled review. Saved right after training, so a rerun after a failed scoring step loads
    # it instead of training again. To retrain, delete <bucket>/models/distill_tags first.
    model_dir = f"{a.bucket}/models/distill_tags/{short}"
    try:
        feat = PipelineModel.load(f"{model_dir}/features")
        models = {t: LogisticRegressionModel.load(f"{model_dir}/{t}") for t in tags}
        print(f"{cat}: loaded saved models from {model_dir}")
    except Exception:                             # not saved yet (or only partly): train and save
        feat, models = fit(d, tags, chosen)
        for t, m in models.items():
            m.write().overwrite().save(f"{model_dir}/{t}")
        feat.write().overwrite().save(f"{model_dir}/features")   # last: its presence means the set is complete
        print(f"{cat}: trained and saved models to {model_dir}")
    products = spark.read.parquet(f"{a.bucket}/silver/products").select("category", "parent_asin", "brand",
                                                                       F.col("title").alias("product_title"))
    tiers = spark.read.parquet(f"{a.bucket}/gold/product_stats").select("category", "parent_asin", "tier")
    low = (spark.read.parquet(f"{a.bucket}/silver/reviews").filter((F.col("category") == cat) & (F.col("rating") <= 2))
           .join(products, ["category", "parent_asin"], "left").join(tiers, ["category", "parent_asin"], "left"))
    scored.append(predict(feat, models, with_doc(low)).select(
        F.col("review_id").cast("string").alias("review_id"), "category", "parent_asin", "brand", "tier", "rating",
        "year_month", *[F.col(f"hat_{t}").alias(t) for t in tags]))

if metrics:
    m = spark.createDataFrame(metrics, "category string, tag string, test_true int, test_said int, test_hit int, "
                                       "precision double, recall double, f1 double, f1_local double")
    m.coalesce(1).write.mode("overwrite").json(f"{a.bucket}/gold/tag_model_metrics")
    m.orderBy("category", F.desc("f1")).show(40, truncate=False)
else:
    out = scored[0].unionByName(scored[1], allowMissingColumns=True)   # other category's tags stay null
    out.write.mode("overwrite").partitionBy("category").parquet(f"{a.bucket}/gold/review_tags")
    r = spark.read.parquet(f"{a.bucket}/gold/review_tags")
    tag_cols = [c for c in r.columns if c not in {"review_id", "category", "parent_asin", "brand", "tier", "rating", "year_month"}]
    r.groupBy("category").agg(F.count("*").alias("reviews"), *[F.round(F.avg(t), 3).alias(t) for t in tag_cols]
                              ).show(truncate=False, vertical=True)
spark.stop()
