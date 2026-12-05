import { describe, expect, it, vi } from 'vitest';
import { parseSseChunk, streamAuthenticatedSse } from '../sseParser';

function makeStreamResponse(chunks: string[], status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const c of chunks) {
        controller.enqueue(encoder.encode(c));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { 'Content-Type': 'text/event-stream' },
  });
}

describe('parseSseChunk', () => {
  it('handles fragmented chunks, CRLF line endings, and multi-line data', () => {
    const first = parseSseChunk('', 'event: progress\r\ndata: {"progress":0.4');
    expect(first.messages).toHaveLength(0);
    expect(first.remainder).toContain('event: progress');

    const second = parseSseChunk(
      first.remainder,
      '5}\r\n\r\n: keepalive comment\r\nevent: log\r\ndata: line one\r\ndata: line two\r\n\r\n',
    );
    expect(second.messages).toHaveLength(2);
    expect(second.messages[0]).toEqual({
      event: 'progress',
      data: '{"progress":0.45}',
      id: undefined,
    });
    expect(second.messages[1]).toEqual({
      event: 'log',
      data: 'line one\nline two',
      id: undefined,
    });
    expect(second.remainder).toBe('');
  });
});

describe('streamAuthenticatedSse', () => {
  it('sends Authorization Bearer headers and parses JSON SSE events', async () => {
    const fetchMock = vi.fn(async () =>
      makeStreamResponse([
        'event: progress\ndata: {"progress":0.5,"stageLabel":"XeLaTeX"}\n\n',
        'event: completed\ndata: {"result":{"jobId":"j1","pageCount":2}}\n\n',
      ]),
    );

    const received: Array<{ event: string; parsed: unknown }> = [];
    await streamAuthenticatedSse({
      url: 'http://127.0.0.1:54321/api/v1/jobs/j1/events',
      headers: { Authorization: 'Bearer secret-token-123' },
      fetchImpl: fetchMock as unknown as typeof fetch,
      onEvent: (msg, parsed) => {
        received.push({ event: msg.event, parsed });
      },
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>)['Authorization']).toBe('Bearer secret-token-123');
    expect((init.headers as Record<string, string>)['Accept']).toBe('text/event-stream');

    expect(received).toHaveLength(2);
    expect(received[0]).toEqual({
      event: 'progress',
      parsed: { progress: 0.5, stageLabel: 'XeLaTeX' },
    });
    expect(received[1]).toEqual({
      event: 'completed',
      parsed: { result: { jobId: 'j1', pageCount: 2 } },
    });
  });

  it('throws on non-2xx SSE HTTP status', async () => {
    const fetchMock = vi.fn(async () => new Response('Unauthorized', { status: 401 }));
    await expect(
      streamAuthenticatedSse({
        url: 'http://127.0.0.1:54321/api/v1/jobs/j1/events',
        fetchImpl: fetchMock as unknown as typeof fetch,
        onEvent: () => {},
      }),
    ).rejects.toThrow('SSE HTTP 401');
  });
});
