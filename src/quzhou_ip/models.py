from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


class SpotInfo(BaseModel):
    name: str
    highlight: str


class ItineraryStop(BaseModel):
    time_slot: str
    spot: str
    activity: str
    tip: str = ""


class TopicInfo(BaseModel):
    id: str
    title: str
    category: str
    season: str
    audience: str
    hook: str
    key_spots: list[SpotInfo]
    food_pairings: list[str]
    practical_tips: list[str]
    hashtags: list[str]
    region: str = ""
    duration_label: str = ""
    itinerary: list[ItineraryStop] = Field(default_factory=list)
    transport_note: str = ""
    budget_note: str = ""
    spice_guide: str = ""
    pitfall_tips: list[str] = Field(default_factory=list)


class PlatformScript(BaseModel):
    platform: str
    platform_label: str
    aspect_ratio: str
    resolution: str
    title: str
    cover_headline: str
    cover_subheadline: str
    spoken_script: str
    caption_body: str
    hashtags: list[str]
    cta: str
    estimated_duration_sec: int
    storyboard: list[dict[str, str]] = Field(default_factory=list)
    publish_channel: str = ""
    scheduled_time: str = ""


class CampaignPack(BaseModel):
    campaign_id: str
    created_at: str
    topic_id: str
    topic_title: str
    studio_voice: str = "warm_bestie"
    persona_name: str
    brand_slogan: str
    compliance_notes: list[str]
    scripts: dict[str, PlatformScript]


class VoiceSynthesisResult(BaseModel):
    provider: str
    audio_path: Path
    wav_path: Path
    subtitle_srt_path: Path
    duration_sec: float


class AvatarRenderResult(BaseModel):
    provider: str
    video_path: Path
    cover_path: Path
    resolution: str
    duration_sec: float
    mode_note: str
    metadata: dict[str, Any] = Field(default_factory=dict)


AvatarProviderName = Literal[
    "wav2lip",
    "local_preview",
    "duix_avatar",
    "musetalk",
    "ditto",
    "livetalking",
    "commercial_webhook",
]
