from media_deduplication import InfraiVectorClient, MediaAsset, ingest_media


def main() -> None:
    asset = MediaAsset(
        asset_id="clip-104",
        creator_id="creator-7",
        title="Behind the scenes: a one-take studio build",
        transcript="I shipped the studio build in one take and explain the wiring.",
    )
    decision = ingest_media(asset, InfraiVectorClient(), "media-near-duplicates", 1536)
    print(f"{decision.action}: {decision.asset_id} (score={decision.score:.3f})")


if __name__ == "__main__":
    main()
