"""Windows desktop host for the existing loopback console."""
import ctypes
import os
import sys
import time
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / 'web' / 'index.html'
HOST = '127.0.0.1'
TITLE = 'FGO 脚本'


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise ValueError('PILOT_PORT 必须为 1 到 65535')
    return port


def matches(port):
    conn = HTTPConnection(HOST, port, timeout=2)
    try:
        expected = INDEX.read_bytes()
        conn.request('GET', '/')
        response = conn.getresponse()
        return response.status == 200 and response.read(len(expected)+1) == expected
    except (OSError, HTTPException):
        return False
    finally:
        conn.close()


@contextmanager
def service(port, scheduler):
    from server import Handler
    try:
        httpd = ThreadingHTTPServer((HOST, port), Handler)
    except OSError as exc:
        if not matches(port):
            raise RuntimeError(f'端口 {port} 无法使用，请检查占用或修改 PILOT_PORT') from exc
        yield port
        return
    with httpd:
        Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            Thread(target=scheduler, daemon=True).start()
            yield httpd.server_port
        finally:
            httpd.shutdown()


def main():
    os.chdir(ROOT)
    # pythonw has no console streams. Some dependencies still write diagnostics.
    if sys.stderr is None:
        sys.stderr = sys.stdout = open(os.devnull, 'w')
    port = port_number(os.getenv('PILOT_PORT', '18765'))
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, f'Local\\FGOPilotDesktop-{port}')
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        user = ctypes.windll.user32
        user.FindWindowW.restype = ctypes.c_void_p
        for _ in range(60):
            hwnd = ctypes.c_void_p(user.FindWindowW(None, TITLE))
            if hwnd:
                if user.IsIconic(hwnd):
                    user.ShowWindow(hwnd, 9)
                user.SetForegroundWindow(hwnd)
                return
            time.sleep(.1)
        raise RuntimeError('控制台正在启动，请稍候。')
    import webview
    import server
    with service(port, server.scheduler) as active:
        webview.create_window(TITLE, f'http://{HOST}:{active}/', width=1240,
                              height=820, min_size=(760, 520), background_color='#fff9ef')
        webview.start(gui='edgechromium', private_mode=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, f'启动失败：{exc}\n请检查 WebView2 并运行 bootstrap.ps1 -SkipData。', TITLE, 16)
        raise
