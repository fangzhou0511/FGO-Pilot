"""Detect touches on the selected emulator, independent of the Windows pointer."""
import re
import subprocess
import threading
from probe import ADB, SERIAL, adb, focus


def touchscreen(description):
    devices = re.split(r'(?m)^add device \d+: (/dev/input/event[0-9]+)\s*$', description)
    required = ('ABS_MT_POSITION_X', 'ABS_MT_POSITION_Y', 'ABS_MT_TRACKING_ID')
    matches = [path for path, spec in zip(devices[1::2], devices[2::2])
               if all(key in spec for key in required)]
    return matches[0] if len(matches) == 1 else None


def touch_command(device):
    if not re.fullmatch('/dev/input/event[0-9]+', device):
        raise ValueError('Invalid touch device')
    # Filter on Android. Send only a press signal, never keys or coordinates.
    # The game window produces kernel contacts. "input tap" injects above this layer.
    return (f'echo READY; getevent -q {device} | '
            'while read -r t c v extra; do case "$t:$c:$v" in '
            '0001:014a:00000001|0003:0039:0*) echo TOUCH;; esac; done')


def switched_away():
    # A transient overlay can take window focus while the game is still resumed.
    # If the process is gone, leave the decision to the existing crash recovery.
    state = adb('shell', 'dumpsys activity activities | '
                'grep -m1 -E "topResumedActivity=|mResumedActivity:"; '
                'if pidof com.bilibili.fatego >/dev/null; then echo FGO_ALIVE; fi')
    return (b'FGO_ALIVE' in state and b'ActivityRecord{' in state
            and b'com.bilibili.fatego/' not in state)


class GameTouch:
    def __init__(self, on_stop):
        self.on_stop = on_stop
        self.process = None
        self.ready = threading.Event()
        self.checking = threading.Event()

    def live(self):
        return self.process is not None and self.process.poll() is None and self.ready.is_set()

    def permits_input(self):
        return self.live() and not self.checking.is_set()

    def arm(self):
        if self.process is not None:
            # A stream lost mid-battle may have missed a manual press.
            return self.live()
        device = touchscreen(adb('shell', 'getevent -pl 2>/dev/null').decode(errors='replace'))
        if not device:
            return False
        proc = subprocess.Popen([ADB, '-s', SERIAL, 'shell', touch_command(device)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.process = proc
        threading.Thread(target=self._listen, args=(proc,), daemon=True).start()
        return self.ready.wait(3) and self.live()

    def _listen(self, proc):
        try:
            for line in proc.stdout:
                if self.process is not proc:
                    return
                if line.strip() == b'READY':
                    self.ready.set()
                elif line.strip() == b'TOUCH':
                    self.checking.set()
                    if focus():
                        if self.process is proc:
                            self.on_stop('FGO 画面手动操作')
                        return
                    if switched_away():
                        if self.process is proc:
                            self.on_stop('已切出 FGO')
                        return
                    self.checking.clear()
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            if self.process is proc:
                self.ready.clear()

    def close(self):
        proc, self.process = self.process, None
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            proc.stdout.close()
        self.ready.clear()
        self.checking.clear()
