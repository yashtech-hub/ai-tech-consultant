"""Multimodal screenshot understanding using Claude Vision with uncertainty tracking."""

from __future__ import annotations

import base64
import httpx
from dataclasses import dataclass
from ingestion.fixtures import FIXTURE_IMAGE_DESCRIPTIONS
from ingestion.parser import ExtractedImage


@dataclass(frozen=True)
class VisionResult:
    description: str
    uncertainty_note: str | None = None
    model_used: str = "mock-vision"


async def analyze_image(
    image: ExtractedImage,
    article_title: str,
    anthropic_api_key: str,
    model: str,
    llm_provider: str,
) -> VisionResult:
    """Describe UI elements, settings, and labels visible in an article screenshot."""
    # Check deterministic fixture first when in mock mode or matching curated BD fixture URLs without live download
    if llm_provider == "mock" or (
        not anthropic_api_key and image.url in FIXTURE_IMAGE_DESCRIPTIONS
    ):
        if image.url in FIXTURE_IMAGE_DESCRIPTIONS:
            desc, uncertainty = FIXTURE_IMAGE_DESCRIPTIONS[image.url]
            return VisionResult(description=desc, uncertainty_note=uncertainty, model_used="fixture-vision")
        fallback = f"Screenshot ({image.alt_text or 'no alt text'}) in '{article_title}'. {image.surrounding_text}"
        return VisionResult(
            description=fallback,
            uncertainty_note="Offline mode: live image pixels not inspected.",
            model_used="mock-vision",
        )

    # Live mode: download image bytes politely and pass to Claude Vision
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            img_resp = await client.get(image.url)
            img_resp.raise_for_status()
            content_type = img_resp.headers.get("content-type", "image/png").split(";")[0].strip()
            if content_type not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
                content_type = "image/png"
            b64_data = base64.standard_b64encode(img_resp.content).decode("ascii")

            prompt = (
                f"You are indexing a help center screenshot from article '{article_title}'. "
                f"Nearby text: {image.surrounding_text}\n"
                "Extract ONLY clearly visible UI labels, navigation paths, buttons, field names, and default values. "
                "If any region is blurry, cropped, or illegible, state 'UNCERTAIN:' followed by what is unclear. "
                "Never guess or invent hidden labels. Keep response concise (<= 80 words)."
            )
            payload = {
                "model": model,
                "max_tokens": 220,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": content_type,
                                    "data": b64_data,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            }
            api_resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
                timeout=30.0,
            )
            api_resp.raise_for_status()
            data = api_resp.json()
            text = "".join(
                block.get("text", "")
                for block in data.get("content", [])
                if block.get("type") == "text"
            ).strip()
            uncertainty = None
            if "UNCERTAIN:" in text:
                parts = text.split("UNCERTAIN:", 1)
                text = parts[0].strip() or text
                uncertainty = parts[1].strip()
            return VisionResult(description=text, uncertainty_note=uncertainty, model_used=model)
    except Exception as exc:
        if image.url in FIXTURE_IMAGE_DESCRIPTIONS:
            desc, uncertainty = FIXTURE_IMAGE_DESCRIPTIONS[image.url]
            return VisionResult(description=desc, uncertainty_note=uncertainty, model_used="fixture-vision-fallback")
        return VisionResult(
            description=f"Image reference ({image.alt_text or image.url}) near {image.surrounding_text}",
            uncertainty_note=f"Vision extraction failed: {type(exc).__name__}",
            model_used="vision-error-fallback",
        )
