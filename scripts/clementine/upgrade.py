# For tests only. Runs an installer as a user does, on a PC that has an older version: answers its question with OK, and clicks through the old version's uninstaller and the new installer.
import os, pathlib, subprocess, sys, time
from PIL import ImageGrab
from pywinauto import Desktop

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
setup, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
order = ['OK', 'Uninstall', 'Install', 'Next >', 'Finish', 'Close']


def tidy():
    """The Arm64 machine starts with a full-screen window about privacy settings"""
    if os.environ.get('RUNNER_ARCH') == 'ARM64': subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, WindowsTerminal -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore'])


p = subprocess.Popen([str(setup)])
end, n, last = time.time() + 400, 0, None
while time.time() < end and p.poll() is None:
    time.sleep(2)
    for w in Desktop(backend='win32').windows(class_name='#32770', visible_only=True):
        try:
            if 'Clementine' not in w.window_text() and w.window_text() != 'Installer Language': continue
            buttons = {b.window_text().replace('&', ''): b for b in w.descendants(class_name='Button') if b.is_visible() and b.is_enabled()}
            # Don't start the app at the end
            run = next((b for t, b in buttons.items() if t.startswith('Run Clementine')), None)
            if run is not None: run.uncheck()
            name = next((t for t in order if t in buttons), None)
            if not name: continue
            text = ' '.join(s.window_text() for s in w.descendants(class_name='Static'))[:110]
            if (w.handle, name, text) != last:
                tidy(); n += 1; ImageGrab.grab().save(out / f'upgrade-{n}.png')
                print(f'{w.window_text()}: {" ".join(text.split())} -> {name}', flush=True)
            last = (w.handle, name, text)
            buttons[name].click()
        except Exception as e: print('Try again:', repr(e)[:150], flush=True)
        break
ImageGrab.grab().save(out / 'upgrade-end.png')
if p.poll() is None: p.kill(); sys.exit('The installer did not end')
print('The installer ended with code', p.returncode)
sys.exit(p.returncode)
