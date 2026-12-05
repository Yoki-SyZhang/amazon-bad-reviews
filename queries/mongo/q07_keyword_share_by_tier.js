// q07  Q1, keyword version: share of low-star reviews whose text mentions a complaint's keywords, per tier
// Question   Q1, done the cheap way: no AI, only Atlas Search over the review text. Compared with DeepSeek's labels
//            (q08) it shows what keywords catch and what they miss.
// Data       Atlas reviews: per product and star rating, the 10 most helpful reviews (10,200 products, 458k reviews)
// Keywords   lucene.english stems words, so "leaking", "leaked" match "leak". Searched in title and text.
//              bad_smell         smell, odor, stink, stench                       both categories
//              container_leak    leak, spill                                      both
//              shipping_problem  shipping, delivery, package, arrived             both
//              skin_hair_damage  rash, burn, itch, breakout, irritation, allergic, hives    Beauty only
//              bad_taste         taste, aftertaste, flavor                        Health only
// Technique  $search (compound: full-text "must" + rating and category "filter", run inside the search index),
//            $unionWith (one $search per tag, results stacked into one output), $group per category x tier,
//            $lookup with a sub-pipeline (low-star reviews per category x tier, the denominator; uses the
//            {category, tier, rating} index)
// Check      n_low per category x tier = a plain count of rating <= 2 reviews (Beauty bad 32,819 etc.)
// Runtime    see queries/README.md
db.reviews.aggregate([
  {"$search": {"index": "reviews_text", "compound": {
      "filter": [{"range": {"path": "rating", "lte": 2}}],
      "must": [{"text": {"query": ["smell", "odor", "stink", "stench"], "path": ["title", "text"]}}]}}},
  {"$group": {"_id": {"category": "$category", "tier": "$tier"}, "n_keyword": {"$sum": 1}}},
  {"$set": {"tag": "bad_smell"}},

  {"$unionWith": {"coll": "reviews", "pipeline": [
    {"$search": {"index": "reviews_text", "compound": {
        "filter": [{"range": {"path": "rating", "lte": 2}}],
        "must": [{"text": {"query": ["leak", "spill"], "path": ["title", "text"]}}]}}},
    {"$group": {"_id": {"category": "$category", "tier": "$tier"}, "n_keyword": {"$sum": 1}}},
    {"$set": {"tag": "container_leak"}}]}},

  {"$unionWith": {"coll": "reviews", "pipeline": [
    {"$search": {"index": "reviews_text", "compound": {
        "filter": [{"range": {"path": "rating", "lte": 2}}],
        "must": [{"text": {"query": ["shipping", "delivery", "package", "arrived"], "path": ["title", "text"]}}]}}},
    {"$group": {"_id": {"category": "$category", "tier": "$tier"}, "n_keyword": {"$sum": 1}}},
    {"$set": {"tag": "shipping_problem"}}]}},

  {"$unionWith": {"coll": "reviews", "pipeline": [
    {"$search": {"index": "reviews_text", "compound": {
        "filter": [{"range": {"path": "rating", "lte": 2}},
                   {"equals": {"path": "category", "value": "Beauty_and_Personal_Care"}}],
        "must": [{"text": {"query": ["rash", "burn", "itch", "breakout", "irritation", "allergic", "hives"],
                           "path": ["title", "text"]}}]}}},
    {"$group": {"_id": {"category": "$category", "tier": "$tier"}, "n_keyword": {"$sum": 1}}},
    {"$set": {"tag": "skin_hair_damage"}}]}},

  {"$unionWith": {"coll": "reviews", "pipeline": [
    {"$search": {"index": "reviews_text", "compound": {
        "filter": [{"range": {"path": "rating", "lte": 2}},
                   {"equals": {"path": "category", "value": "Health_and_Household"}}],
        "must": [{"text": {"query": ["taste", "aftertaste", "flavor"], "path": ["title", "text"]}}]}}},
    {"$group": {"_id": {"category": "$category", "tier": "$tier"}, "n_keyword": {"$sum": 1}}},
    {"$set": {"tag": "bad_taste"}}]}},

  {"$lookup": {"from": "reviews",
               "let": {"c": "$_id.category", "t": "$_id.tier"},
               "pipeline": [
                 {"$match": {"rating": {"$lte": 2},
                             "$expr": {"$and": [{"$eq": ["$category", "$$c"]}, {"$eq": ["$tier", "$$t"]}]}}},
                 {"$count": "n"}],
               "as": "low"}},
  {"$replaceWith": {"tag": "$tag",
                    "category": {"$arrayElemAt": [{"$split": ["$_id.category", "_"]}, 0]},
                    "tier": "$_id.tier",
                    "n_keyword": "$n_keyword",
                    "n_low": {"$first": "$low.n"},
                    "share": {"$round": [{"$divide": ["$n_keyword", {"$first": "$low.n"}]}, 4]}}},
  {"$sort": {"tag": 1, "category": 1, "tier": 1}}
])
