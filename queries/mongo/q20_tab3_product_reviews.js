// q20  Dashboard product page: one product's most helpful low-star reviews, overall and for each complaint
// Question   What do this product's unhappy customers actually say, about each complaint? The page shows 5 reviews
//            and lets the reader switch between "most helpful" and one complaint without asking Atlas again.
// Inputs     {asin} (parent_asin): python queries/run_mongo.py q20 --param asin=...
// Data       reviews: the sample of the 10 most helpful reviews per star rating of 10,200 products (so at most 20
//            low-star reviews per product); tags = the complaints the model found (mongo/add_review_tags.py).
//            Products outside the sample return nothing.
// Result     one document: counts = [{_id: complaint, n}], most_helpful = 5 reviews,
//            by_complaint = [{_id: complaint, reviews: the 5 most helpful with it}]
// Technique  $match on the {parent_asin, rating} index, $facet for three answers in one pass, $unwind + $group with
//            $topN for the top 5 of every complaint, $substrCP to cut long texts
// Check      counts.n = reviews in by_complaint when n <= 5; every review in by_complaint has that complaint in tags
// Runtime    see queries/README.md
db.reviews.aggregate([
  {"$match": {"parent_asin": "{asin}", "rating": {"$lte": 2}}},
  {"$project": {"_id": 0, "rating": 1, "title": 1, "helpful_vote": 1, "year_month": 1, "verified_purchase": 1,
                "tags": 1, "complaint": "$tags", "text": {"$substrCP": ["$text", 0, 600]}}},
  {"$facet": {
    "counts": [
      {"$unwind": "$complaint"},
      {"$group": {"_id": "$complaint", "n": {"$sum": 1}}},
      {"$sort": {"n": -1, "_id": 1}}],
    "most_helpful": [
      {"$sort": {"helpful_vote": -1, "rating": 1}},
      {"$limit": 5},
      {"$project": {"complaint": 0}}],
    "by_complaint": [
      {"$unwind": "$complaint"},
      {"$group": {"_id": "$complaint",
                  "reviews": {"$topN": {"n": 5, "sortBy": {"helpful_vote": -1, "rating": 1},
                                        "output": {"rating": "$rating", "title": "$title", "text": "$text",
                                                   "helpful_vote": "$helpful_vote", "year_month": "$year_month",
                                                   "verified_purchase": "$verified_purchase", "tags": "$tags"}}}}},
      {"$sort": {"_id": 1}}]
  }}
])
