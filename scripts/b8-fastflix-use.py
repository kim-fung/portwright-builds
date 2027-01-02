# For tests only. Opens a video in a built FastFlix with its own window, starts the encode and looks at the result.
import ctypes, json, os, pathlib, re, subprocess, sys, time
from PIL import ImageGrab
from pywinauto import Desktop
from pywinauto.keyboard import send_keys

exe, video, out = (pathlib.Path(p).resolve() for p in sys.argv[1:4]); expect = sys.argv[4]
out.mkdir(parents=True, exist_ok=True)
def clear(): subprocess.run(['powershell', '-Command', 'Get-Process WWAHost, UserOOBEBroker, CloudExperienceHost*, wsl -ErrorAction Ignore | Stop-Process -Force'], capture_output=True)  # windows of a new machine that cover the screen
log = open(out / 'console.txt', 'w', encoding='utf-8')
clear()
app = subprocess.Popen([str(exe)], stdout=log, stderr=subprocess.STDOUT, env=os.environ | {'PYTHONIOENCODING': 'utf-8'}, creationflags=subprocess.CREATE_NO_WINDOW)

def picture(name):
    clear(); time.sleep(1)
    try: ImageGrab.grab().save(out / f'{name}.png')
    except Exception as e: print('No picture:', e)

def end(text):
    picture('end'); log.flush()
    print(text); print((out / 'console.txt').read_text('utf-8', 'replace')[-5000:])
    subprocess.run(['taskkill', '/f', '/t', '/pid', str(app.pid)], capture_output=True); sys.exit(1)

def wait(seconds, test):
    stop = time.time() + seconds
    while time.time() < stop:
        try:
            r = test()
            if r: return r
        except Exception as e: last = e
        time.sleep(2)

def button(text):
    for w in Desktop(backend='uia').windows():
        if w.element_info.class_name == 'ConsoleWindowClass': continue
        if 'FastFlix' not in w.window_text(): continue
        for b in w.descendants(control_type='Button'):
            if b.window_text().strip() == text: return b

source = wait(120, lambda: button('Source')) or end('The main window did not appear')
time.sleep(8); picture('1-start')
window = source.top_level_parent(); ctypes.windll.user32.SetWindowPos(window.handle, 0, 0, 0, 0, 0, 1)
clear(); time.sleep(1); source.click_input()
time.sleep(6); picture('2-open')
def file_window():
    for w in Desktop(backend='uia').windows():
        if 'Open Video' in w.window_text(): return w
        if 'FastFlix' in w.window_text():
            for c in w.descendants(control_type='Window'):
                if 'Open Video' in c.window_text(): return c
window = wait(60, file_window) or end('The file window did not open')
name = next(e for e in window.descendants(control_type='Edit') if e.element_info.automation_id == '1148')
name.set_edit_text(str(video)); time.sleep(2); picture('2-open')
open_button = next(b for b in window.descendants(control_type='Button') if b.element_info.automation_id == '1')
for how in (open_button.click_input, open_button.invoke, lambda: send_keys('{ENTER}')):
    try: how()
    except Exception as e: print('Open button:', repr(e)[:150])
    time.sleep(5)
    if not file_window(): break
else: print('The file window is still open, with', repr(name.get_value()))
time.sleep(20); picture('3-video')
before = set(video.parent.iterdir())
convert = wait(30, lambda: button('Convert')) or end('No Convert button')
convert.click_input(); time.sleep(5); picture('4-encode')
new = wait(300, lambda: [f for f in video.parent.iterdir() if f not in before and f.suffix in ('.mkv', '.mp4') and f.stat().st_size > 1000]) or end('No new video')
probe = lambda: json.loads(subprocess.run([str(ffprobe), '-v', 'error', '-of', 'json', '-show_streams', '-show_format', str(new[0])], capture_output=True, text=True).stdout)
ffprobe = next(pathlib.Path(os.environ['APPDATA']).rglob('ffprobe.exe'))
info = wait(600, lambda: (i := probe())['format'].get('duration') and i) or end('The video is not finished')
size = new[0].stat().st_size; time.sleep(5)
picture('5-done')
v = next(s for s in info['streams'] if s['codec_type'] == 'video')
print('Encoded:', new[0].name, size, 'bytes,', v['codec_name'], v['width'], 'x', v['height'], info['format']['duration'], 's')
machines = subprocess.run(['powershell', '-Command', "Get-CimInstance Win32_Process | ? ExecutablePath -like '*FastFlix*' | % { $_.Name + ' ' + $_.ExecutablePath }"], capture_output=True, text=True).stdout
print(machines)
log.flush(); text = (out / 'console.txt').read_text('utf-8', 'replace')
for line in text.splitlines():
    if re.search(r'error|warn|traceback|exception|hdr10', line, re.I): print('  console:', line[:220])
subprocess.run(['taskkill', '/f', '/t', '/pid', str(app.pid)], capture_output=True)
assert v['codec_name'] in ('hevc', 'h264', 'av1') and float(info['format']['duration']) > 1

