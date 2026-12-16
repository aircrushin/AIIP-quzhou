"""Editable copy is separate from server-owned render and publishing metadata."""
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from quzhou_ip.campaign_templates import estimate_seconds
from quzhou_ip.config_loader import load_persona
from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.errors import ServiceError
from quzhou_ip.models import CampaignPack
from quzhou_ip.studio_ai import StudioAI, rewrite


class Copy(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = Field(min_length=1, max_length=300)
    caption_body: str = Field(min_length=1, max_length=12000)
    spoken_script: str = Field(min_length=1, max_length=4000)
    cover_headline: str = Field(min_length=1, max_length=120)
    cover_subheadline: str = Field(min_length=1, max_length=300)


class Draft(BaseModel):
    model_config = ConfigDict(extra='forbid')
    topic_id: str | None = Field(default=None, max_length=100)
    custom_brief: str | None = Field(default=None, max_length=1000)
    scripts: dict[str, Copy] | None = None


def prepare(data: object, root: Path, *, final: bool = False) -> CampaignPack:
    try:
        draft = Draft.model_validate(data)
        if bool(draft.topic_id) == bool((draft.custom_brief or '').strip()):
            raise ValueError
        if final and not draft.scripts:
            raise ValueError
        pack = generate_campaign_pack(topic_id=draft.topic_id, custom_brief=draft.custom_brief or None,
                                      studio_ai=StudioAI(copy_provider='template'), root=root)
        if draft.scripts is not None:
            if draft.scripts.keys() != pack.scripts.keys():
                raise ValueError
            for key, copy in draft.scripts.items():
                for field, value in copy.model_dump().items():
                    if not value.strip():
                        raise ValueError
                    setattr(pack.scripts[key], field, value)
                pack.scripts[key].estimated_duration_sec = estimate_seconds(copy.spoken_script)
        if final:
            pack.campaign_id += '_' + uuid4().hex[:8]
        return pack
    except ValueError:
        raise ServiceError('请检查选题、六端稿件完整性和文字长度。') from None


def plan(payload: dict, root: Path) -> dict:
    pack = prepare(payload.get('draft'), root)
    targets = payload.get('targets', list(pack.scripts))
    instruction = payload.get('instruction', '')
    if (not isinstance(targets, list) or not targets or
            any(not isinstance(k, str) or k not in pack.scripts for k in targets) or
            not isinstance(instruction, str) or len(instruction) > 1000):
        raise ServiceError('请检查改稿范围与要求。')
    ai = StudioAI.parse_job(payload.get('ai', {'copy_provider': 'template'}), '', True)
    if instruction and ai.copy_provider == 'template':
        raise ServiceError('自由改稿需要先配置文案服务。')
    scope = pack.model_copy(update={'scripts': {key: pack.scripts[key] for key in targets}})
    if ai.copy_provider != 'template':
        rewrite(scope, ai, load_persona(root=root), instruction=instruction)
    try:
        scripts = {key: Copy.model_validate(script, from_attributes=True).model_dump()
                   for key, script in pack.scripts.items()}
    except ValidationError:
        raise ServiceError('文案超出长度或格式限制，原稿已保留。') from None
    return {'topic_id': payload['draft'].get('topic_id'), 'custom_brief': payload['draft'].get('custom_brief'),
            'scripts': scripts}
