import { describe, expect, it } from 'vitest';
import { analyzeDiagnostics, safeReadJson, safeWriteJson } from '../studioHelpers';

describe('safeReadJson / safeWriteJson persistence helpers', () => {
  it('reads and writes valid JSON payloads cleanly', () => {
    const store = new Map<string, string>();
    const mockStorage = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => {
        store.set(k, v);
      },
    };

    expect(safeWriteJson(mockStorage, 'prefs', { theme: 'dark', seed: 7 })).toBe(true);
    expect(safeReadJson(mockStorage, 'prefs', { theme: 'light', seed: 1 })).toEqual({
      theme: 'dark',
      seed: 7,
    });
  });

  it('returns fallback on malformed JSON or storage errors', () => {
    const brokenStorage = {
      getItem: () => '{bad json',
      setItem: () => {
        throw new Error('QuotaExceededError');
      },
    };

    expect(safeReadJson(brokenStorage, 'prefs', { ok: true })).toEqual({ ok: true });
    expect(safeWriteJson(brokenStorage, 'prefs', { ok: false })).toBe(false);
  });
});

describe('analyzeDiagnostics', () => {
  it('returns zero errors for balanced Markdown + LaTeX', () => {
    const content = `# 理论力学\n\n$$\nL = T - V\n$$\n\n\\begin{align*}\nx &= 1\n\\end{align*}`;
    expect(analyzeDiagnostics(content)).toHaveLength(0);
  });

  it('flags unclosed $$ blocks and mismatched \\begin / \\end environments', () => {
    const content = `# Broken\n\n$$\n\\begin{pmatrix}\n1 & 2\n`;
    const diags = analyzeDiagnostics(content);
    expect(diags.some((d) => d.severity === 'warning' && d.message.includes('$$'))).toBe(true);
    expect(diags.some((d) => d.severity === 'error' && d.message.includes('mismatch'))).toBe(true);
  });
});
