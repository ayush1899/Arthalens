import { describe, expect, it } from 'vitest';
import { formatINR, humanizeINR, formatPct } from './format';
import { direction, directionGlyph } from './a11y';

describe('Indian formatting', () => {
  it('formats INR with lakh/crore grouping', () => {
    // en-IN grouping puts the first comma after 2 digits from the thousands group
    expect(formatINR(1234567.5)).toContain('12,34,567');
    expect(formatINR(100)).toBe('₹100.00');
  });

  it('humanizes to L and Cr', () => {
    expect(humanizeINR(15000000)).toContain('Cr');
    expect(humanizeINR(250000)).toContain('L');
  });

  it('formats percentages with sign', () => {
    expect(formatPct(1.5)).toBe('+1.50%');
    expect(formatPct(-2)).toBe('-2.00%');
  });

  it('handles null/undefined gracefully', () => {
    expect(formatINR(null)).toBe('—');
    expect(formatPct(undefined)).toBe('—');
  });
});

describe('accessibility direction helpers', () => {
  it('maps numbers to directions and glyphs (not colour alone)', () => {
    expect(direction(5)).toBe('up');
    expect(direction(-5)).toBe('down');
    expect(direction(0)).toBe('flat');
    expect(directionGlyph('up')).toBe('▲');
    expect(directionGlyph('down')).toBe('▼');
  });
});
