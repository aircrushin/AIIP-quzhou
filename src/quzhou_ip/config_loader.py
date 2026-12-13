from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

from quzhou_ip.models import TopicInfo


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_yaml(relative_path: str | Path, root: Path = PROJECT_ROOT) -> dict[str, Any]:
    path = Path(relative_path)
    if not path.is_absolute():
        path = root / path
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_persona(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_yaml("config/ip_persona.yaml", root=root)


def load_platforms(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    data = load_yaml("config/platforms.yaml", root=root)
    return data.get("platforms", {})


def macos_avatar_provider(avatar_cfg: dict[str, Any]) -> str:
    provider = avatar_cfg.get('macos_provider', 'wav2lip')
    if provider not in ('wav2lip', 'local_preview'):
        raise ValueError('macos_provider 仅支持 wav2lip 或 local_preview')
    return provider


def default_avatar_provider(avatar_cfg: dict[str, Any]) -> str:
    if sys.platform == 'darwin':
        return macos_avatar_provider(avatar_cfg)
    return avatar_cfg.get('provider', 'local_preview')


def load_runtime(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_yaml("config/runtime.yaml", root=root)


def load_knowledge(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_yaml("knowledge/quzhou_knowledge.yaml", root=root)


def load_broll_library(
    relative_path: str | Path = "config/broll_library.yaml",
    root: Path = PROJECT_ROOT,
) -> list[dict[str, Any]]:
    path = Path(relative_path)
    if not path.is_absolute():
        path = root / path
    if not path.exists():
        return []
    data = load_yaml(path, root=root)
    items = data.get("items", [])
    return items if isinstance(items, list) else []


def load_action_library(
    relative_path: str | Path = "config/action_library.yaml",
    root: Path = PROJECT_ROOT,
) -> list[dict[str, Any]]:
    path = Path(relative_path)
    if not path.is_absolute():
        path = root / path
    if not path.exists():
        return []
    data = load_yaml(path, root=root)
    actions = data.get("actions", [])
    return actions if isinstance(actions, list) else []


def list_topics(root: Path = PROJECT_ROOT) -> list[TopicInfo]:
    knowledge = load_knowledge(root=root)
    return [TopicInfo.model_validate(item) for item in knowledge.get("topics", [])]


def get_topic(topic_id: str, root: Path = PROJECT_ROOT) -> TopicInfo:
    topics = list_topics(root=root)
    for topic in topics:
        if topic.id == topic_id:
            return topic
    available = ", ".join(topic.id for topic in topics)
    raise ValueError(f"未找到主题 '{topic_id}'，可用主题: {available}")
