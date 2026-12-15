"""Six-channel copy via the Studio's local-only, tool-free Claude Code harness."""
import json
from pathlib import Path

from pydantic import ValidationError

from . import local_harness, studio_draft
from .config_loader import load_persona
from .marketing import marketing_brief
from .studio_ai import ServiceError


def plan_campaign(payload: dict, root: Path) -> dict:
    instruction = payload.get('instruction', '')
    if not isinstance(instruction, str) or len(instruction) > 1000:
        raise ServiceError('请检查改稿要求。')
    # Use the same validated source and editable fields as the manual editor.
    draft = studio_draft.plan({**payload, 'ai': {'copy_provider': 'template'}, 'instruction': ''}, root)
    scripts = draft['scripts']
    targets = payload.get('targets', list(scripts))
    selected = {key: scripts[key] for key in targets}
    persona = load_persona(root=root)
    prompt = (
        '你是衢州文旅推荐官「衢有礼」的主编。按平台特点创作标题、发布正文、口播和封面，'
        '保留真实地名、美食和原有篇幅，不编造价格、政策或活动。严格保持稿件结构，每个字段均为非空文本。'
        f"语气：{persona['voice']['style']}。性格：{persona['personality']['traits']}。"
        f'{marketing_brief(selected)}\n选题：{draft["custom_brief"] or draft["topic_id"]}'
        f'\n稿件：{json.dumps(selected, ensure_ascii=False)}'
    )
    if instruction:
        prompt += f'\n仅按以下要求改稿，未涉及的字段逐字保留：{instruction}'
    copy_schema = studio_draft.Copy.model_json_schema()
    schema = {'type': 'object', 'additionalProperties': False, 'required': list(selected),
              'properties': {key: copy_schema for key in selected}}
    result = local_harness.ask('claude', prompt, schema, model='claude-opus-5-5', timeout=300.0)
    try:
        if result.keys() != selected.keys():
            raise ValueError
        for key, raw in result.items():
            copy = studio_draft.Copy.model_validate(raw).model_dump()
            if not all(value.strip() for value in copy.values()):
                raise ValueError
            scripts[key] = copy
    except (ValidationError, ValueError):
        raise ServiceError('Claude 返回的文案不完整或超出长度限制，原稿已保留。') from None
    return draft
