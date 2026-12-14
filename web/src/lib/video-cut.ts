export type Span = [number, number]; // milliseconds on the original movie
export const MIN_MS = 200;

export function splitAt(spans: Span[], time: number): Span[] | null {
  if (spans.length >= 32) return null;
  const i = spans.findIndex(([a, b]) => time - a >= MIN_MS && b - time >= MIN_MS);
  if (i < 0) return null;
  return [...spans.slice(0, i), [spans[i][0], time], [time, spans[i][1]], ...spans.slice(i + 1)];
}

export function bounds(spans: Span[], i: number, edge: 0 | 1, duration: number): Span {
  return edge === 0 ? [spans[i - 1]?.[1] ?? 0, spans[i][1] - MIN_MS]
    : [spans[i][0] + MIN_MS, spans[i + 1]?.[0] ?? duration];
}

export function trim(spans: Span[], i: number, edge: 0 | 1, time: number, duration: number): Span[] {
  const [min, max] = bounds(spans, i, edge, duration);
  const result = spans.slice();
  result[i] = [...spans[i]];
  result[i][edge] = Math.min(max, Math.max(min, Math.round(time)));
  return result;
}

export function validCuts(value: unknown, duration: number): value is Span[] {
  return Array.isArray(value) && value.length > 0 && value.length <= 32 && value.every((span, i) =>
    Array.isArray(span) && span.length === 2 && span.every(Number.isInteger) &&
    span[0] >= (i ? value[i - 1][1] : 0) && span[1] <= duration && span[1] - span[0] >= MIN_MS);
}
