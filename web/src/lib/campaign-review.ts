import { fieldKeys, keys, type Channel, type Draft, type Field } from './campaign.ts';

export function changedFields(before: Draft | undefined, after: Draft): Partial<Record<Channel, Field[]>> {
  const changes: Partial<Record<Channel, Field[]>> = {};
  if (!before) return changes;
  for (const channel of keys) {
    const fields = fieldKeys.filter(field => before.scripts[channel][field] !== after.scripts[channel][field]);
    if (fields.length) changes[channel] = fields;
  }
  return changes;
}

// Keep identical context outside the highlighted replacement. Compare Unicode
// code points so an emoji shared only at the UTF-16 surrogate level isn't split.
export function editSpan(before: string, after: string) {
  const a = Array.from(before), b = Array.from(after);
  let start = 0, end = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  while (end < a.length - start && end < b.length - start && a[a.length - end - 1] === b[b.length - end - 1]) end++;
  return {
    prefix: b.slice(0, start).join(''),
    removed: a.slice(start, a.length - end).join(''),
    added: b.slice(start, b.length - end).join(''),
    suffix: b.slice(b.length - end).join(''),
  };
}
