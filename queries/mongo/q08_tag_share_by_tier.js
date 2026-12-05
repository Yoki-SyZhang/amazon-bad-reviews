// q08  Ask it twice (2 of 2), side A: share of low-star reviews with each complaint tag, per tier, from Atlas
// Question   Q1 on DeepSeek's own labels: in the label sample (500 low-star reviews per category x tier), what
//            share of reviews makes each complaint? Side B is q09: the same numbers in DuckDB from the label files.
// Technique  $match on the sample part, $group with $push to keep each tier's review count next to its tags,
//            two $unwind (array of tag arrays -> one row per tag), $group again, $cond to put tiers side by side
// Check      every row equals q09 (shares to 4 decimals)
// Runtime    see queries/README.md
db.review_labels.aggregate([
  {"$match": {"split": "label"}},
  {"$group": {"_id": {"category": "$category", "tier": "$tier"},
              "n_reviews": {"$sum": 1},
              "tags": {"$push": "$tags"}}},
  {"$unwind": "$tags"},
  {"$unwind": "$tags"},
  {"$group": {"_id": {"category": "$_id.category", "tier": "$_id.tier", "tag": "$tags"},
              "n_tag": {"$sum": 1},
              "n_reviews": {"$first": "$n_reviews"}}},
  {"$set": {"share": {"$divide": ["$n_tag", "$n_reviews"]}}},
  {"$group": {"_id": {"category": "$_id.category", "tag": "$_id.tag"},
              "good": {"$sum": {"$cond": [{"$eq": ["$_id.tier", "good"]}, "$share", 0]}},
              "mid":  {"$sum": {"$cond": [{"$eq": ["$_id.tier", "mid"]},  "$share", 0]}},
              "bad":  {"$sum": {"$cond": [{"$eq": ["$_id.tier", "bad"]},  "$share", 0]}}}},
  {"$project": {"_id": 0,
                "category": {"$arrayElemAt": [{"$split": ["$_id.category", "_"]}, 0]},
                "tag": "$_id.tag",
                "good": {"$round": ["$good", 4]},
                "mid":  {"$round": ["$mid", 4]},
                "bad":  {"$round": ["$bad", 4]},
                "bad_minus_good": {"$round": [{"$subtract": ["$bad", "$good"]}, 4]}}},
  {"$sort": {"category": 1, "bad_minus_good": -1}}
])
