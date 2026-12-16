"""Six-channel copy via the Studio's local-only, tool-free Claude Code harness."""
from collections.abc import Callable
import json
from pathlib import Path
from threading import Event
import time

from annotated_types import MaxLen
from pydantic import ValidationError
from pydantic_core import from_json

from quzhou_ip import local_harness, studio_draft
from quzhou_ip.config_loader import load_persona
from quzhou_ip.errors import ServiceError
from quzhou_ip.marketing import marketing_brief


CampaignEvent = Callable[[str, dict], None]
_FIELD_LIMITS = {
    name: limit.max_length
    for name, field in studio_draft.Copy.model_fields.items()
    for limit in field.metadata if isinstance(limit, MaxLen)
}


class _Preview:
    """Forward copy only, never Claude's thinking, prompts, tool names or logs."""

    def __init__(self, targets: dict, emit: CampaignEvent) -> None:
        self.targets = targets
        self.emit = emit
        self.snapshots: dict[str, dict] = {}
        self.block = None
        self.buffer = ''
        self.next_update = 0.0

    def show(self, data: object) -> None:
        if not isinstance(data, dict):
            return
        for channel in self.targets:
            raw = data.get(channel)
            if not isinstance(raw, dict):
                continue
            fields = {
                field: value[:limit]
                for field, limit in _FIELD_LIMITS.items()
                if isinstance(value := raw.get(field), str) and value.strip()
            }
            if fields and fields != self.snapshots.get(channel):
                self.snapshots[channel] = fields
                self.emit('copy', {'channel': channel, 'fields': fields})

    def flush(self) -> None:
        if not self.buffer or time.monotonic() < self.next_update:
            return
        self.next_update = time.monotonic() + 0.08
        try:
            data = from_json(self.buffer, allow_partial='trailing-strings')
        except (ValueError, UnicodeError):
            return
        self.show(data)

    def receive(self, event: dict) -> None:
        if event.get('kind') != 'tool_use':
            return
        data = event.get('data') or {}
        item = event.get('item_id')
        if data.get('name') == 'StructuredOutput' and item:
            if self.block != item:
                self.block, self.buffer, self.next_update = item, '', 0.0
            if event.get('replace'):
                self.show(data.get('input'))
                self.buffer = ''
                return
        if self.block and self.block == item and event.get('delta'):
            self.buffer += event.get('text', '')
            self.flush()


def plan_campaign(payload: dict, root: Path, *, emit: CampaignEvent | None = None,
                  cancel_event: Event | None = None, on_tick: Callable[[], None] | None = None) -> dict:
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
    if emit is None:
        result = local_harness.ask('claude', prompt, schema, model='claude-opus-5-5', timeout=300.0)
    else:
        emit('phase', {'phase': 'writing'})
        preview = _Preview(selected, emit)

        def tick() -> None:
            if on_tick:
                on_tick()
            if not (cancel_event and cancel_event.is_set()):
                preview.flush()

        try:
            result, _ = local_harness.stream(
                'claude', prompt, schema, model='claude-opus-5-5', timeout=300.0,
                on_event=preview.receive, on_tick=tick, cancel_event=cancel_event,
            )
        except local_harness.HarnessStreamError as exc:
            message = str(exc)
            if '合规的分镜' in message:
                message = 'Claude 没有返回完整的六端文案。请重试或切换本地模板。'
            raise ServiceError(message) from None
        preview.show(result)
        emit('phase', {'phase': 'checking'})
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
