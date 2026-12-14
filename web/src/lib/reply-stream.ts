import type { HarnessEvent } from './chat.ts';

// Only decode complete escape sequences. The closing quote, title and shots may
// not have arrived yet, so parsing the whole document would delay the reply.
function partialReply(source: string): string {
  const match = /(?:\{|,)\s*"reply"\s*:\s*"((?:[^"\\]|\\(?:["\\/bfnrt]|u[\da-fA-F]{4}))*)/.exec(source);
  if (!match) return '';
  try {
    return JSON.parse(`"${match[1]}"`);
  } catch {
    return '';
  }
}

export function createReplyStream(show: (text: string) => void) {
  const blocks = new Map<string, string>();
  const structured = new Set<string>();
  let last = '';

  return (event: HarnessEvent) => {
    const key = event.item_id ?? event.kind;
    let reply: string;
    if (event.kind === 'tool_use') {
      const tool = event.data as { name?: string; input?: { reply?: unknown } } | undefined;
      // Claude sends the tool name at block start, then only the item ID.
      if (tool?.name === 'StructuredOutput') structured.add(key);
      if (!structured.has(key)) return;
      if (typeof tool?.input?.reply === 'string') {
        reply = tool.input.reply;
      } else {
        const json = (blocks.get(key) ?? '') + (event.text ?? '');
        blocks.set(key, json);
        reply = partialReply(json);
      }
    } else if (event.kind === 'text' && event.text) {
      // Claude sends deltas; Codex updates and final blocks are snapshots.
      const text = event.delta ? (blocks.get(key) ?? '') + event.text : event.text;
      blocks.set(key, text);
      reply = /^\s*(?:\{|`)/.test(text) ? partialReply(text) : text;
    } else {
      return;
    }

    const visible = reply.replaceAll('[昵称]', '小礼').replaceAll('[全名]', '衢有礼')
      .replace(/\[(?:昵称?|全名?)?$|[\uD800-\uDBFF]$/, '');
    if (visible && visible !== last) {
      last = visible;
      show(visible);
    }
  };
}
