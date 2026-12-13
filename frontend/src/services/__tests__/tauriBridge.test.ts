import { afterEach, describe, expect, it, vi } from 'vitest';
import { isTauriRuntime, TauriBridge } from '../tauriBridge';

const originalWindow = globalThis.window;

afterEach(() => {
  if (originalWindow === undefined) {
    // @ts-expect-error restoring test global
    delete globalThis.window;
  } else {
    globalThis.window = originalWindow;
  }
});

describe('TauriBridge', () => {
  it('falls back cleanly in browser mode when __TAURI_INTERNALS__ is absent', async () => {
    // @ts-expect-error minimal test window
    globalThis.window = {};
    const bridge = new TauriBridge();

    expect(isTauriRuntime()).toBe(false);
    expect(await bridge.getSidecarInfo()).toBeNull();
    expect(await bridge.restartSidecar()).toBeNull();
    expect(await bridge.getBootstrapConfig()).toBeNull();
    expect(await bridge.pickDirectory('E:\\HolographData')).toBeNull();
    expect(await bridge.pickFiles({ multiple: true })).toBeNull();
    expect(await bridge.saveFileDialog({ defaultName: 'hand.holograph-hand' })).toBeNull();
    expect(await bridge.openPathInOs('E:\\HolographData')).toBe(false);

    const setRes = await bridge.setDataRoot('E:\\CustomData');
    expect(setRes).toEqual({ version: 1, dataRoot: 'E:\\CustomData' });

    const plat = await bridge.getPlatformInfo();
    expect(plat.isTauri).toBe(false);
  });

  it('invokes all Tauri IPC commands accurately when __TAURI_INTERNALS__ is present', async () => {
    const invokeMock = vi.fn(async (cmd: string, args?: Record<string, unknown>) => {
      switch (cmd) {
        case 'get_sidecar_info':
          return { port: 51234, token: 'tok-abc', pid: 4242, status: 'running' };
        case 'restart_sidecar':
          return { port: 51235, token: 'tok-def', pid: 4243, status: 'running' };
        case 'get_bootstrap_config':
          return {
            config: {
              version: 1,
              dataRoot: 'E:\\HolographData',
              paths: { outputDir: 'E:\\HolographData\\output' },
            },
            configFile: 'C:\\Users\\Test\\AppData\\Roaming\\HolographStudio\\bootstrap.json',
          };
        case 'set_data_root':
          return { version: 1, dataRoot: args?.dataRoot };
        case 'pick_directory':
          return 'E:\\PickedFolder';
        case 'pick_files':
          return ['E:\\Notes\\hw1.pdf', 'E:\\Notes\\hw2.pdf'];
        case 'save_file_dialog':
          return 'E:\\Exports\\alice.holograph-hand';
        case 'open_path_in_os':
          return undefined;
        case 'get_platform_info':
          return { os: 'windows', arch: 'x86_64' };
        case 'get_sidecar_diagnostics':
          return {
            status: 'running',
            port: 51234,
            error: null,
            lastStderr: ['ready'],
            pythonPath: 'E:\\Holograph Studio\\runtime\\python\\python.exe',
            texBin: 'E:\\Holograph Studio\\runtime\\tinytex\\bin\\windows',
            resourceDir: 'E:\\Holograph Studio',
            dataRoot: 'E:\\HolographData',
            pythonPresent: true,
            tinytexPresent: true,
          };
        case 'install_python_runtime':
          return {
            component: 'python',
            ok: true,
            sidecar: { port: 51299, token: 'py-new-tok', status: 'running', running: true },
          };
        case 'install_tinytex_runtime':
          return {
            component: 'tinytex',
            ok: true,
            installDir: 'E:\\HolographData\\runtime\\tinytex',
            sidecar: { port: 51300, token: 'tex-new-tok', status: 'running', running: true },
            diagnostics: { texBin: 'E:\\HolographData\\runtime\\tinytex\\bin\\windows', tinytexPresent: true },
          };
        default:
          throw new Error(`Unexpected IPC command: ${cmd}`);
      }
    });

    // @ts-expect-error test mock window
    globalThis.window = { __TAURI_INTERNALS__: { invoke: invokeMock } };
    const bridge = new TauriBridge();

    expect(isTauriRuntime()).toBe(true);

    const info = await bridge.getSidecarInfo();
    expect(info).toEqual({
      port: 51234,
      token: 'tok-abc',
      baseUrl: 'http://127.0.0.1:51234/api/v1',
      pid: 4242,
      status: 'running',
      running: true,
      apiVersion: 'v1',
      lastError: null,
      recentLogs: undefined,
    });

    const restarted = await bridge.restartSidecar();
    expect(restarted?.port).toBe(51235);
    expect(restarted?.token).toBe('tok-def');

    const boot = await bridge.getBootstrapConfig();
    expect(boot?.dataRoot).toBe('E:\\HolographData');
    expect(boot?.paths?.outputDir).toBe('E:\\HolographData\\output');

    expect(await bridge.pickDirectory('E:\\')).toBe('E:\\PickedFolder');
    expect(await bridge.pickFiles({ multiple: true })).toEqual(['E:\\Notes\\hw1.pdf', 'E:\\Notes\\hw2.pdf']);
    expect(
      await bridge.saveFileDialog({
        title: '导出并另存为',
        defaultDir: 'D:\\Homework',
        defaultName: 'alice.holograph-hand',
        filters: [{ name: 'PDF', extensions: ['pdf'] }],
      }),
    ).toBe('E:\\Exports\\alice.holograph-hand');
    expect(invokeMock).toHaveBeenCalledWith('save_file_dialog', {
      title: '导出并另存为',
      defaultDir: 'D:\\Homework',
      defaultName: 'alice.holograph-hand',
      filters: [{ name: 'PDF', extensions: ['pdf'] }],
    });
    expect(await bridge.openPathInOs('E:\\HolographData\\hw.pdf', true)).toBe(true);
    expect(invokeMock).toHaveBeenCalledWith('open_path_in_os', {
      path: 'E:\\HolographData\\hw.pdf',
      reveal: true,
    });
    expect(await bridge.getPlatformInfo()).toEqual({ os: 'windows', arch: 'x86_64', isTauri: true });

    const diag = await bridge.getSidecarDiagnostics();
    expect(diag).toMatchObject({
      status: 'running',
      port: 51234,
      pythonPresent: true,
      tinytexPresent: true,
      lastStderr: ['ready'],
    });

    const pyInfo = await bridge.installPythonRuntime('cn');
    expect(pyInfo?.port).toBe(51299);
    expect(pyInfo?.token).toBe('py-new-tok');

    const texRes = await bridge.installTinytexRuntime('cn');
    expect(texRes.texBin).toBe('E:\\HolographData\\runtime\\tinytex\\bin\\windows');
    expect(texRes.sidecar?.port).toBe(51300);
  });
});
