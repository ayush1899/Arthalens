// Accessibility helpers so gains/losses are NEVER conveyed by colour alone:
// every change also carries a sign, an arrow glyph and an aria-label.

export type Direction = 'up' | 'down' | 'flat';

export function direction(value: number | null | undefined): Direction {
  if (value === null || value === undefined || Number.isNaN(value)) return 'flat';
  if (value > 0) return 'up';
  if (value < 0) return 'down';
  return 'flat';
}

export function directionGlyph(dir: Direction): string {
  return dir === 'up' ? '▲' : dir === 'down' ? '▼' : '◆';
}

export function directionLabel(dir: Direction): string {
  return dir === 'up' ? 'up' : dir === 'down' ? 'down' : 'unchanged';
}
