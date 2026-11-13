"""Semantic near-duplicate detection for media ingestion."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Sequence


@dataclass(frozen=True)
class MediaAsset:
    asset_id: str
    creator_id: str
    title: str
    transcript: str


@dataclass(frozen=True)
class ProcessingJob:
    job_id: str
    asset_id: str
    state: str


@dataclass(frozen=True)
class DeliveryDecision:
    asset_id: str
    job_id: str
    action: str
    matched_asset_id: str | None
    score: float


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected ({status}): {code}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiVectorClient:
    """Small HTTP client that keeps envelope handling in one place."""

    def __init__(self, api_key: str | None = None, opener: Callable[..., Any] | None = None):
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self._opener = opener or urllib.request.urlopen
        self.base_url = "https://api.infrai.cc"

    def _request(self, path: str, payload: dict[str, Any], attempts: int = 3) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(attempts):
            try:
                with self._opener(request) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                if status == 429 and attempt + 1 < attempts:
                    retry_after = response.headers.get("Retry-After", "") if "response" in locals() else ""
                    delay = float(retry_after) if retry_after.isdigit() else 2**attempt
                    time.sleep(delay)
                    continue
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            return envelope
        raise InfraiError("REQUEST_REJECTED", {}, status)

    def create_collection(self, collection: str, dimension: int) -> dict[str, Any]:
        return self._request("/v1/vector/collection/create", {
            "collection": collection,
            "dimension": dimension,
            "metric": "cosine",
            "metadata": {"purpose": "media-near-duplicate-detection"},
        })

    def upsert(self, collection: str, vectors: list[dict[str, Any]]) -> dict[str, Any]:
        return self._request("/v1/vector/upsert", {"collection": collection, "vectors": vectors})

    def query(self, collection: str, embedding: list[float], top_k: int = 1) -> dict[str, Any]:
        return self._request("/v1/vector/query", {
            "collection": collection,
            "embedding": embedding,
            "top_k": top_k,
            "filter": {},
            "include_metadata": True,
        })


def embed_text(text: str) -> list[float]:
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["INFRAI_API_KEY"], base_url="https://api.infrai.cc/v1")
    result = client.embeddings.create(input=text, model="text-embedding-3-small")
    return list(result.data[0].embedding)


def decide_delivery(asset: MediaAsset, job: ProcessingJob, matches: Sequence[dict[str, Any]], threshold: float = 0.92) -> DeliveryDecision:
    best = matches[0] if matches else {}
    score = float(best.get("score", 0.0))
    metadata = best.get("metadata", {})
    duplicate = score >= threshold and metadata.get("asset_id") != asset.asset_id
    return DeliveryDecision(
        asset_id=asset.asset_id,
        job_id=job.job_id,
        action="hold-near-duplicate" if duplicate else "deliver-to-creator",
        matched_asset_id=metadata.get("asset_id") if duplicate else None,
        score=score,
    )


def ingest_media(asset: MediaAsset, client: InfraiVectorClient, collection: str, dimension: int) -> DeliveryDecision:
    job = ProcessingJob(job_id=f"job-{asset.asset_id}", asset_id=asset.asset_id, state="embedding")
    embedding = embed_text(f"{asset.title}\n{asset.transcript}")
    client.create_collection(collection, dimension)
    result = client.query(collection, embedding)
    matches = result.get("data", {}).get("matches", [])
    decision = decide_delivery(asset, job, matches)
    if decision.action == "deliver-to-creator":
        client.upsert(collection, [{"id": asset.asset_id, "embedding": embedding, "metadata": {"asset_id": asset.asset_id, "creator_id": asset.creator_id}}])
    return decision
