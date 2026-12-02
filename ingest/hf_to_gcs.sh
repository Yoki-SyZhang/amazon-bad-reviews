#!/bin/bash
# ① Ingest: copy raw Amazon Reviews 2023 files from Hugging Face into GCS.
#
# Each file is streamed straight into GCS (curl | gcloud storage cp -), so it
# never touches local disk. Run it on a GCP machine that can reach the internet
# (we used the Dataproc master behind Cloud NAT; the network inside GCP is fast).
#
# Usage:
#   bash hf_to_gcs.sh gs://BUCKET Beauty_and_Personal_Care Health_and_Household
#   REVIEWS_ONLY=1 bash hf_to_gcs.sh gs://BUCKET All_Beauty Books ...   # benchmark: no meta
#
# Writes to:  gs://BUCKET/raw/review_categories/<CAT>.jsonl
#             gs://BUCKET/raw/meta_categories/meta_<CAT>.jsonl
set -uo pipefail
DEST=$1; shift
REPO=McAuley-Lab/Amazon-Reviews-2023
BASE=https://huggingface.co/datasets/$REPO/resolve/main/raw
LOG=ingest_log.txt

hf_size() {   # expected file size in bytes, from the Hugging Face API
  local dir=$(dirname "$1") name=$(basename "$1")
  curl -sS "https://huggingface.co/api/datasets/$REPO/tree/main/raw/$dir" |
    python3 -c "import json,sys; print(next(x['size'] for x in json.load(sys.stdin) if x['path'].endswith('/$name')))"
}

copy_one() {
  local f=$1 start=$(date +%s)
  # --http1.1: the HF CDN resets long HTTP/2 streams; pipefail makes a curl error fail the copy
  if ! curl -sSfL --http1.1 --retry 5 "$BASE/$f" | gcloud storage cp -q - "$DEST/raw/$f"; then
    echo "FAILED  $f  (copy error)" | tee -a $LOG; return 1
  fi
  local secs=$(( $(date +%s) - start ))
  local want=$(hf_size "$f")
  local have=$(gcloud storage ls -l "$DEST/raw/$f" | awk 'NR==1{print $1}')
  if [ "$have" != "$want" ]; then
    echo "FAILED  $f  have=$have want=$want bytes" | tee -a $LOG; return 1
  fi
  echo "OK  $f  bytes=$have  seconds=$secs  MB/s=$(( have / 1000000 / (secs > 0 ? secs : 1) ))" | tee -a $LOG
}

for CAT in "$@"; do        # all files in parallel, one HTTP stream each
  copy_one "review_categories/$CAT.jsonl" &
  [ "${REVIEWS_ONLY:-0}" = 1 ] || copy_one "meta_categories/meta_$CAT.jsonl" &
done
wait
echo "done: $(grep -c '^OK' $LOG) OK, $(grep -c '^FAILED' $LOG) FAILED (see $LOG)"
