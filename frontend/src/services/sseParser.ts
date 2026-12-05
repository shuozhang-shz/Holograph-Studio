export interface SseMessage {
  event: string;
  data: string;
  id?: string;
}

export interface ParsedSseResult {
  messages: SseMessage[];
  remainder: string;
}

/**
 * Pure incremental Server-Sent Events parser.
 * Handles LF and CRLF delimiters, multi-line data fields, and arbitrary chunk splits.
 */
export function parseSseChunk(buffer: string, chunk: string): ParsedSseResult {
  const combined = (buffer + chunk).replace(/\r\n/g, '\n');
  const blocks = combined.split('\n\n');
  const remainder = blocks.pop() ?? '';
  const messages: SseMessage[] = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let event = 'message';
    let id: string | undefined;
    const dataLines: string[] = [];

    for (const rawLine of block.split('\n')) {
      if (!rawLine || rawLine.startsWith(':')) continue;
      const colonIdx = rawLine.indexOf(':');
      const field = colonIdx === -1 ? rawLine : rawLine.slice(0, colonIdx);
      let val = colonIdx === -1 ? '' : rawLine.slice(colonIdx + 1);
      if (val.startsWith(' ')) {
        val = val.slice(1);
      }

      if (field === 'event') {
        event = val || 'message';
      } else if (field === 'data') {
        dataLines.push(val);
      } else if (field === 'id') {
        id = val;
      }
    }

    if (dataLines.length > 0 || event !== 'message') {
      messages.push({
        event,
        data: dataLines.join('\n'),
        id,
      });
    }
  }

  return { messages, remainder };
}

export interface StreamSseOptions {
  url: string;
  headers?: HeadersInit;
  signal?: AbortSignal;
  fetchImpl?: typeof fetch;
  onEvent: (msg: SseMessage, parsedJson: unknown | null) => void;
}

/**
 * Streams SSE events using fetch() + ReadableStream so Authorization: Bearer headers
 * can be sent safely (unlike browser native EventSource).
 */
export async function streamAuthenticatedSse(options: StreamSseOptions): Promise<void> {
  const fetchFn = options.fetchImpl ?? fetch;
  const response = await fetchFn(options.url, {
    method: 'GET',
    headers: {
      Accept: 'text/event-stream',
      ...(options.headers ?? {}),
    },
    signal: options.signal,
  });

  if (!response.ok) {
    const errText = await response.text().catch(() => response.statusText);
    throw new Error(`SSE HTTP ${response.status}: ${errText}`);
  }

  if (!response.body) {
    throw new Error('SSE response has no readable body stream');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatch = (msg: SseMessage) => {
    let parsed: unknown | null = null;
    if (msg.data) {
      try {
        parsed = JSON.parse(msg.data);
      } catch {
        parsed = null;
      }
    }
    options.onEvent(msg, parsed);
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        if (buffer.trim()) {
          const final = parseSseChunk(buffer, '\n\n');
          for (const msg of final.messages) {
            dispatch(msg);
          }
        }
        break;
      }
      const chunkText = decoder.decode(value, { stream: true });
      const { messages, remainder } = parseSseChunk(buffer, chunkText);
      buffer = remainder;
      for (const msg of messages) {
        dispatch(msg);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
