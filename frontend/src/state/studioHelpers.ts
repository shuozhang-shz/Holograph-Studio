import type { EditorDiagnostic } from '../types/holograph';

export function safeReadJson<T>(
  storage: Pick<Storage, 'getItem'> | null | undefined,
  key: string,
  fallback: T,
): T {
  if (!storage) return fallback;
  try {
    const raw = storage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function safeWriteJson(
  storage: Pick<Storage, 'setItem'> | null | undefined,
  key: string,
  value: unknown,
): boolean {
  if (!storage) return false;
  try {
    storage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

export function analyzeDiagnostics(content: string): EditorDiagnostic[] {
  const list: EditorDiagnostic[] = [];
  const lines = content.split('\n');
  let openBlocks = 0;
  let openBlockLine = 1;
  lines.forEach((line, i) => {
    const lineNo = i + 1;
    const trimmed = line.trim();
    if (trimmed === '$$') {
      if (openBlocks === 0) {
        openBlocks = 1;
        openBlockLine = lineNo;
      } else {
        openBlocks = 0;
      }
    }
    const beginCount = (line.match(/\\begin\{/g) || []).length;
    const endCount = (line.match(/\\end\{/g) || []).length;
    if (beginCount > endCount && line.includes('}') === false) {
      list.push({
        id: `brace-${lineNo}`,
        severity: 'error',
        line: lineNo,
        message: 'Unclosed \\begin{...} environment declaration',
      });
    }
  });
  if (openBlocks > 0) {
    list.push({
      id: `mathblock-${openBlockLine}`,
      severity: 'warning',
      line: openBlockLine,
      message: 'Unclosed display math block ($$)',
    });
  }
  const beginAll = (content.match(/\\begin\{([a-zA-Z*]+)\}/g) || []).length;
  const endAll = (content.match(/\\end\{([a-zA-Z*]+)\}/g) || []).length;
  if (beginAll !== endAll) {
    list.push({
      id: 'env-mismatch',
      severity: 'error',
      line: lines.length,
      message: `LaTeX environment mismatch: ${beginAll} \\begin vs ${endAll} \\end`,
    });
  }
  return list;
}
