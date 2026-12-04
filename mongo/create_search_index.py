# ④ Atlas Search index on review text, then one test: regex vs $search on the same question.
#
# Index "reviews_text" on reviews:
#   text, title                         full text, lucene.english: lowercase, drop stop words, stem (leaking -> leak)
#   rating, tier, category, parent_asin filters inside $search, so "low-star reviews of Health that mention leak"
#                                       runs in the search engine in one step (dashboard search box, Chat tab)
# Fields not listed are not indexed (dynamic: false): smaller index, M0 has 512 MB.
# The index is built in the background by Atlas; the script waits until it can be queried.
# Rerunning drops and rebuilds it.
#
# Reads   Atlas collection reviews; MONGODB_URI, MONGODB_DB from .env (a user that can write)
# Writes  the search index reviews_text
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

ROOT = Path(__file__).resolve().parent.parent
NAME = "reviews_text"
WORD = "leak"                                     # test word; a complaint type in the tag set (container_leak)
TEXT = {"type": "string", "analyzer": "lucene.english"}
TOKEN = {"type": "token"}                         # exact value, for filters (like a plain index, but inside $search)
DEFINITION = {"mappings": {"dynamic": False, "fields": {
    "text": TEXT, "title": TEXT,
    "rating": {"type": "number"}, "tier": TOKEN, "category": TOKEN, "parent_asin": TOKEN}}}

load_dotenv(ROOT / ".env")
reviews = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]["reviews"]

def status():
    found = list(reviews.list_search_indexes(NAME))
    return found[0] if found else None

if status():                                      # rerun: drop the old one and wait until it is gone
    reviews.drop_search_index(NAME)
    while status():
        time.sleep(5)
t0 = time.time()
reviews.create_search_index(SearchIndexModel(definition=DEFINITION, name=NAME))
while not (s := status()) or not s.get("queryable"):
    print(f"  {time.time() - t0:4.0f}s  status {s.get('status') if s else 'starting'}")
    time.sleep(15)
print(f"index {NAME} ready in {time.time() - t0:.0f}s\n")

# The same question two ways: how many 1-2 star reviews mention "leak"?
low = {"rating": {"$lte": 2}}
t = time.time()
n_regex = reviews.count_documents({**low, "$or": [{"text": re.compile(WORD, re.I)}, {"title": re.compile(WORD, re.I)}]})
t_regex = time.time() - t

query = {"index": NAME, "compound": {
    "must": [{"text": {"query": WORD, "path": ["text", "title"]}}],
    "filter": [{"range": {"path": "rating", "lte": 2}}]}}
t = time.time()
n_search = next(reviews.aggregate([{"$searchMeta": {**query, "count": {"type": "total"}}}]))["count"]["total"]
t_search = time.time() - t
print(f"1-2 star reviews mentioning '{WORD}':  regex {n_regex:,} in {t_regex:.2f}s   $search {n_search:,} in {t_search:.2f}s")

# Where the two disagree: words regex counts as "leak" (substring) vs word forms $search finds (stemming)
forms = {}
for d in reviews.find({**low, "text": re.compile(WORD, re.I)}, {"text": 1}):
    for w in re.findall(rf"\w*{WORD}\w*", d["text"].lower()):
        forms[w] = forms.get(w, 0) + 1
print("words containing 'leak' in those reviews:", sorted(forms.items(), key=lambda x: -x[1])[:10])

print("\nmost relevant 3 ($search score):")
for d in reviews.aggregate([{"$search": query}, {"$limit": 3},
                            {"$project": {"rating": 1, "title": 1, "score": {"$meta": "searchScore"}}}]):
    print(f"  {d['score']:.2f}  {d['rating']:.0f}*  {d['title'][:80]}")
