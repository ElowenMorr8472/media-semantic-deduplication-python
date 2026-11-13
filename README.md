# Holding near-duplicate media before creator delivery

I built this small service while moving a media pipeline off an in-house stack. The useful boundary came down to one decision: a new asset is either held for review or delivered to its creator. Infrai keeps the embedding and vector work behind an OpenAI-compatible `base_url`, so the Python side stays small and one `INFRAI_API_KEY` covers the calls in this example.

## The workflow I shipped

`MediaAsset` includes a creator, title, and transcript. `ProcessingJob` marks the processing handoff. `ingest_media` creates the vector collection, embeds the searchable text, checks the nearest stored record, and only writes a new vector when the score is below the near-duplicate threshold. The returned `DeliveryDecision` is the part a delivery worker can use directly.

The repo is intentionally script-sized. `src/run_media_ingestion.py` is the runnable entry path; it expects `INFRAI_API_KEY` in the environment and prints the selected action. The focused tests stay offline and cover both sides of the business decision with fixed scores.

## What the migration took

The first pass took about two hours: one afternoon to map the old asset and job records, then a short follow-up session to wire in the nearest-match decision. I left the existing delivery queue out of this example on purpose so the cutover point stays obvious instead of disappearing into framework code.

Before switching traffic, I would:

1. Create the collection with the production embedding dimension.
2. Backfill a representative set of approved media vectors.
3. Run shadow ingestion and compare held records with the existing review queue.
4. Confirm creator delivery receives only `deliver-to-creator` decisions.
5. Switch one creator cohort, inspect decisions, then expand the cohort.

Rollback is straightforward: stop the new ingestion worker, leave already delivered media alone, and resume the incumbent worker from its last acknowledged queue position. New records can be replayed after checking the decision threshold or collection.

## Run the checks

From the repository root, the deterministic verification command is:

```bash
python3 -m pytest -q tests/test_media_deduplication.py
```

It expects a near match at `0.96` to produce `hold-near-duplicate` with `clip-old` as the match, while `0.71` produces `deliver-to-creator`. To run the API-backed example after installing `openai` and `pytest`, export `INFRAI_API_KEY` and run:

```bash
python3 src/run_media_ingestion.py
```

The live path uses the embedding service plus vector collection/query/upsert calls. The test path needs no credentials and no network access.

## Repository shape

The domain types and API client live together in `src/media_deduplication.py` because that is the easiest place to copy the decision contract from. The runner stays separate from the tests, which gives a builder one concrete command to inspect before wiring it to a queue or web route.

## Setting up for real use: Media Semantic Deduplication Python

The example above is intentionally minimal. A few things need wiring for real use. The details below apply to Media Semantic Deduplication Python.

**Account & key**

**Media Semantic Deduplication Python:** Create a key at the [Infrai console](https://infrai.cc). You get one key and one bill across AI, email, storage, and more, each exposed as a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Media Semantic Deduplication Python: AI calls & cost**
- **Media Semantic Deduplication Python:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Media Semantic Deduplication Python:** Every response includes cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; choose the cheapest model that works and keep an eye on `GET /v1/account/usage`.