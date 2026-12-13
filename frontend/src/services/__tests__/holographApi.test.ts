import { describe, expect, it, vi } from 'vitest';
import { DEFAULT_RENDER_OPTIONS } from '../../data/catalog';
import { HolographApiClient, SidecarApiError } from '../holographApi';
import type { TauriBridge } from '../tauriBridge';

function createMockBridge(port = 54321, token = 'test-bearer-token'): TauriBridge {
  const info = {
    port,
    token,
    baseUrl: `http://127.0.0.1:${port}/api/v1`,
    apiVersion: 'v1',
    status: 'running',
    running: true,
  };
  return {
    isDesktopRuntime: vi.fn(() => true),
    getSidecarInfo: vi.fn(async () => info),
    getSidecarRawStatus: vi.fn(async () => ({ status: 'running', info, lastError: null })),
    getSidecarDiagnostics: vi.fn(async () => null),
    restartSidecar: vi.fn(async () => ({
      port: port + 1,
      token: `${token}-2`,
      baseUrl: `http://127.0.0.1:${port + 1}/api/v1`,
      apiVersion: 'v1',
      status: 'running',
      running: true,
    })),
    setDataRoot: vi.fn(async (dataRoot: string) => ({ version: 1, dataRoot })),
  } as unknown as TauriBridge;
}

describe('HolographApiClient', () => {
  it('resolves sidecar connection from TauriBridge and adapts /api/v1/health schema', async () => {
    const fetchMock = vi.fn(async () =>
      new Response(
        JSON.stringify({
          status: 'ok',
          sidecarVersion: '0.1.2',
          platform: 'win32',
          python: { version: '3.12.10', executable: 'E:\\Holograph\\backend\\.venv\\Scripts\\python.exe' },
          tex: { available: true, binDir: 'E:\\Holograph\\runtime\\tinytex\\bin\\windows', version: 'XeTeX 3.14' },
          pandoc: { available: true, path: 'pandoc.exe' },
          gpu: { cudaAvailable: true, torchInstalled: false, deviceName: 'RTX 4060 Ti', vramMb: 8188 },
          assets: { presetPackInstalled: true, presetsReadyCount: 15, presetsTotalCount: 15, renderDataReady: true, mlPackReady: false },
          paths: { dataRoot: 'E:\\HolographData', modelsDir: 'E:\\HolographData\\models' },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    const health = await client.checkHealth();
    expect(health.connection).toBe('live');
    expect(health.endpoint).toBe('http://127.0.0.1:54321/api/v1');
    expect(health.xelatex.installed).toBe(true);
    expect(health.presetPack.installed).toBe(true);
    expect(health.presetPack.presetsInstalled).toBe(15);
    expect(health.gpu.name).toBe('RTX 4060 Ti');

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('http://127.0.0.1:54321/api/v1/health');
    expect((init.headers as Record<string, string>)['Authorization']).toBe('Bearer test-bearer-token');
  });

  it('streams SSE render job and converts protected page image into authenticated Blob URL', async () => {
    const origCreateObjectURL = URL.createObjectURL;
    URL.createObjectURL = vi.fn(() => 'blob:http://localhost/page-1-png');

    try {
      const encoder = new TextEncoder();
      const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const headers = (init?.headers ?? {}) as Record<string, string>;
        expect(headers['Authorization']).toBe('Bearer test-bearer-token');

        if (url.endsWith('/api/v1/render')) {
          const parsedBody = JSON.parse(String(init?.body));
          // PDF look should also request ipad PNG so WebView renders crisp image instead of PDF iframe
          expect(parsedBody.options.looks).toEqual(['pdf', 'ipad']);
          return new Response(
            JSON.stringify({ jobId: 'job_99', eventsUrl: '/api/v1/jobs/job_99/events' }),
            { status: 202, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/v1/jobs/job_99/events')) {
          const stream = new ReadableStream<Uint8Array>({
            start(c) {
              c.enqueue(encoder.encode('event: progress\ndata: {"progress":0.6,"stageLabel":"Typesetting"}\n\n'));
              c.enqueue(
                encoder.encode(
                  'event: completed\ndata: {"result":{"jobId":"job_99","elapsedMs":1850,"artifacts":{"pages":[{"page":1,"ipadUrl":"/api/v1/render/job_99/pages/1/ipad"}]}}}\n\n',
                ),
              );
              c.close();
            },
          });
          return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
        }
        if (url.endsWith('/api/v1/render/job_99/pages/1/ipad')) {
          return new Response(new Blob(['fake-png'], { type: 'image/png' }), {
            status: 200,
            headers: { 'Content-Type': 'image/png' },
          });
        }
        throw new Error(`Unexpected fetch URL: ${url}`);
      });

      const progressEvents: number[] = [];
      const client = new HolographApiClient({
        fetchImpl: fetchMock as unknown as typeof fetch,
        bridge: createMockBridge(),
      });

      const res = await client.renderDocument(
        { title: 'hw1', format: 'md', content: '# Test', options: DEFAULT_RENDER_OPTIONS },
        { onProgress: (pct) => progressEvents.push(pct) },
      );

      expect(res.mode).toBe('live');
      expect(res.jobId).toBe('job_99');
      expect(res.pages).toHaveLength(1);
      expect(res.pages[0].url).toBe('blob:http://localhost/page-1-png');
      expect(progressEvents).toEqual([60]);
    } finally {
      URL.createObjectURL = origCreateObjectURL;
    }
  });

  it('propagates SidecarApiError on explicit backend 4xx/5xx instead of silently faking simulation', async () => {
    const fetchMock = vi.fn(async () =>
      new Response(
        JSON.stringify({
          error: { code: 'TEX_COMPILE_ERROR', message: 'Undefined control sequence \\foo', hint: 'Check LaTeX syntax' },
        }),
        { status: 422, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    await expect(
      client.renderDocument({ title: 'bad', format: 'md', content: '$\\foo$', options: DEFAULT_RENDER_OPTIONS }),
    ).rejects.toThrow(SidecarApiError);
  });

  it('falls back to offline simulation when sidecar network is unreachable', async () => {
    const fetchMock = vi.fn(async () => {
      throw new TypeError('Failed to fetch');
    });

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    const res = await client.renderDocument({
      title: 'offline_doc',
      format: 'md',
      content: '# Offline Test',
      options: DEFAULT_RENDER_OPTIONS,
    });
    expect(res.mode).toBe('simulation');
    expect(res.pages.length).toBeGreaterThanOrEqual(1);
  });

  it('does not latch connectionResolved when desktop sidecar is still starting, and picks up port once ready', async () => {
    let ready = false;
    const bridge = {
      isDesktopRuntime: vi.fn(() => true),
      getSidecarInfo: vi.fn(async () =>
        ready
          ? { port: 54999, token: 'ready-tok', baseUrl: 'http://127.0.0.1:54999/api/v1', status: 'running', running: true }
          : null,
      ),
      getSidecarRawStatus: vi.fn(async () =>
        ready
          ? {
              status: 'running',
              info: { port: 54999, token: 'ready-tok', baseUrl: 'http://127.0.0.1:54999/api/v1', status: 'running', running: true },
              lastError: null,
            }
          : { status: 'starting', info: null, lastError: null },
      ),
      getSidecarDiagnostics: vi.fn(async () => ({
        status: 'starting',
        port: null,
        error: null,
        lastStderr: [],
        pythonPresent: true,
        tinytexPresent: true,
      })),
    } as unknown as TauriBridge;

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes(':54999')) {
        expect((init?.headers as Record<string, string>)['Authorization']).toBe('Bearer ready-tok');
        return new Response(
          JSON.stringify({
            status: 'ok',
            python: { version: '3.12' },
            mlPack: {
              gpuAvailable: true,
              gpuName: 'RTX 4060 Ti',
              vramMb: 8188,
              torchInstalled: true,
              cudaAvailable: true,
              modelsInstalled: true,
              missingPackages: [],
              missingCheckpoints: [],
              ready: true,
            },
          }),
          { status: 200 },
        );
      }
      throw new TypeError('connection refused');
    });

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge,
    });

    const first = await client.checkHealth();
    expect(first.connection).toBe('starting');
    expect(first.endpoint).toBe('');

    ready = true;
    const second = await client.checkHealth();
    expect(second.connection).toBe('live');
    expect(second.endpoint).toBe('http://127.0.0.1:54999/api/v1');
    expect(second.mlPack.ready).toBe(true);
    expect(second.mlPack.torchCudaReady).toBe(true);
    expect(second.mlPack.modelsInstalled).toBe(true);
  });

  it('throws SIDECAR_OFFLINE error instead of faking success when ML pack install runs while offline', async () => {
    const fetchMock = vi.fn(async () => {
      throw new TypeError('Failed to fetch');
    });
    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    await expect(client.manageMlPack({ action: 'install_all', mirrorMode: 'cn' })).rejects.toThrow(SidecarApiError);
  });

  it('sends { mirror, url } matching backend /api/v1/assets/tinytex contract', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      expect(url).toContain('/api/v1/assets/tinytex');
      const body = JSON.parse(String(init?.body));
      expect(body).toEqual({ mirror: 'official', url: 'https://mirror.example/tinytex.exe' });
      expect('mirrorMode' in body).toBe(false);
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    await client.installTinytexViaSidecar({
      mirrorMode: 'official',
      mirror: 'https://mirror.example/tinytex.exe',
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('refreshes sidecar port and token after setDataRoot before calling PUT /settings/paths', async () => {
    let activePort = 54001;
    let activeToken = 'old-token';
    const bridge = {
      isDesktopRuntime: vi.fn(() => true),
      getSidecarInfo: vi.fn(async () => ({
        port: activePort,
        token: activeToken,
        baseUrl: `http://127.0.0.1:${activePort}/api/v1`,
        running: true,
      })),
      setDataRoot: vi.fn(async (dataRoot: string) => {
        activePort = 54002;
        activeToken = 'restarted-token';
        return { version: 1, dataRoot };
      }),
    } as unknown as TauriBridge;

    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }));
    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge,
    });

    await client.ensureConnection();
    const res = await client.saveStorageDirectories({
      dataRoot: 'E:\\NewData',
      modelsDir: 'E:\\NewData\\models',
      cacheDir: 'E:\\NewData\\cache',
      outputDir: 'E:\\NewData\\output',
      freeSpaceGb: 100,
      usedByAppGb: 1,
    });

    expect(res.simulated).toBe(false);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('http://127.0.0.1:54002/api/v1/settings/paths');
    expect((init.headers as Record<string, string>)['Authorization']).toBe('Bearer restarted-token');
  });

  it('preserves sheet_paper source, explicit mode, and real SSE build profile stats', async () => {
    const encoder = new TextEncoder();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/api/v1/hands')) {
        return new Response(
          JSON.stringify({
            presets: [],
            profiles: [
              {
                name: 'paper_hand',
                source: 'sheet_paper',
                mode: 'quality',
                hasFinetunedModel: false,
                calibrated: true,
                glyphCount: 2450,
                sizeMb: 21.3,
                sampleChars: '永和九年',
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/profiles/build')) {
        return new Response(JSON.stringify({ jobId: 'pjob_1', eventsUrl: '/api/v1/jobs/pjob_1/events' }), {
          status: 202,
        });
      }
      if (url.endsWith('/api/v1/jobs/pjob_1/events')) {
        const stream = new ReadableStream<Uint8Array>({
          start(c) {
            c.enqueue(
              encoder.encode(
                'event: completed\ndata: {"result":{"profile":{"name":"alice","source":"sheet_paper","mode":"fast","calibrated":true,"glyphCount":1987,"sizeMb":14.7,"sampleChars":"电磁力学"}}}\n\n',
              ),
            );
            c.close();
          },
        });
        return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
      }
      throw new Error(`Unexpected URL ${url}`);
    });

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    const hands = await client.listHands();
    expect(hands.profiles[0]).toMatchObject({
      name: 'paper_hand',
      source: 'sheet_paper',
      mode: 'quality',
      glyphCount: 2450,
      sizeMb: 21.3,
      sampleChars: '永和九年',
    });

    const built = await client.startProfileBuild({
      name: 'alice',
      sourceType: 'sheet_paper',
      mode: 'fast',
      inputPaths: ['E:\\scan1.jpg'],
      fileNames: ['scan1.jpg'],
    });
    expect(built).toMatchObject({
      name: 'alice',
      source: 'sheet_paper',
      mode: 'fast',
      glyphCount: 1987,
      sizeMb: 14.7,
      sampleChars: '电磁力学',
    });
  });

  it('sends headerAlign/headerPos in render and parses headerBox/headerAnchors + targetPath export', async () => {
    const encoder = new TextEncoder();
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/api/v1/render')) {
        const body = JSON.parse(String(init?.body));
        expect(body.options.headerAlign).toBe('custom');
        expect(body.options.headerPos).toEqual({ x: 0.25, y: 0.18 });
        return new Response(JSON.stringify({ jobId: 'hdr_job', eventsUrl: '/api/v1/jobs/hdr_job/events' }), {
          status: 202,
        });
      }
      if (url.endsWith('/api/v1/jobs/hdr_job/events')) {
        const stream = new ReadableStream<Uint8Array>({
          start(c) {
            c.enqueue(
              encoder.encode(
                'event: completed\ndata: {"result":{"jobId":"hdr_job","elapsedMs":900,"headerBox":{"x":0.12,"y":0.16,"w":0.26,"h":0.04,"cx":0.25,"cy":0.18},"headerAnchors":{"left":{"x":0.18,"y":0.055},"center":{"x":0.5,"y":0.055},"right":{"x":0.82,"y":0.055}},"artifacts":{"pages":[{"page":1}]}}}\n\n',
              ),
            );
            c.close();
          },
        });
        return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
      }
      if (url.endsWith('/api/v1/render/hdr_job/export')) {
        const body = JSON.parse(String(init?.body));
        expect(body.targetPath).toBe('D:\\Homework\\作业3_最终版.pdf');
        expect(body.format).toBe('pdf');
        return new Response(
          JSON.stringify({
            files: ['D:\\Homework\\作业3_最终版.pdf'],
            primaryPath: 'D:\\Homework\\作业3_最终版.pdf',
            savedDir: 'D:\\Homework',
          }),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL ${url}`);
    });

    const client = new HolographApiClient({
      fetchImpl: fetchMock as unknown as typeof fetch,
      bridge: createMockBridge(),
    });

    const rendered = await client.renderDocument({
      title: '作业3',
      format: 'md',
      content: '# Test',
      options: {
        ...DEFAULT_RENDER_OPTIONS,
        header: '张三 202401',
        headerAlign: 'custom',
        headerPos: { x: 0.25, y: 0.18 },
      },
    });

    expect(rendered.headerBox).toEqual({ x: 0.12, y: 0.16, w: 0.26, h: 0.04, cx: 0.25, cy: 0.18 });
    expect(rendered.headerAnchors?.center).toEqual({ x: 0.5, y: 0.055 });

    const exp = await client.exportRendered(
      'hdr_job',
      'pdf',
      'pdf',
      'D:\\Homework',
      '作业3',
      'D:\\Homework\\作业3_最终版.pdf',
    );
    expect(exp.simulated).toBe(false);
    expect(exp.primaryPath).toBe('D:\\Homework\\作业3_最终版.pdf');
    expect(exp.savedDir).toBe('D:\\Homework');
  });
});
