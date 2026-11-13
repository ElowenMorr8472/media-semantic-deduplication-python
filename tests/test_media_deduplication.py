from src.media_deduplication import MediaAsset, ProcessingJob, decide_delivery


def test_semantic_match_is_held_before_creator_delivery() -> None:
    asset = MediaAsset("clip-new", "creator-7", "Studio build", "A one-take wiring walkthrough")
    job = ProcessingJob("job-clip-new", asset.asset_id, "embedding")
    decision = decide_delivery(asset, job, [{"score": 0.96, "metadata": {"asset_id": "clip-old"}}])

    assert decision.action == "hold-near-duplicate"
    assert decision.matched_asset_id == "clip-old"


def test_different_media_is_delivered() -> None:
    asset = MediaAsset("clip-new", "creator-7", "Studio build", "A one-take wiring walkthrough")
    job = ProcessingJob("job-clip-new", asset.asset_id, "embedding")
    decision = decide_delivery(asset, job, [{"score": 0.71, "metadata": {"asset_id": "clip-old"}}])

    assert decision.action == "deliver-to-creator"
    assert decision.matched_asset_id is None
