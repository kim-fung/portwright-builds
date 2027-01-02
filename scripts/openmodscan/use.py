# For tests only. Starts a small Modbus TCP server, lets OpenModScan connect to it, compares the values in its windows with the values of the server, and writes registers and coils with its dialogs.
import ctypes, os, pathlib, socket, socketserver, struct, subprocess, sys, threading, time
from PIL import ImageGrab
from pywinauto import Application

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
exe, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
bad = []


def check(name, ok, more=''):
    print(('ok      ' if ok else 'FAILED  ') + name, more, flush=True)
    if not ok: bad.append(name)


# The server: function codes 1, 2, 3, 4, 5, 6, 15 and 16
holding = [(i * 257 + 11) % 65536 for i in range(200)]
holding[100:104] = struct.unpack('>4H', struct.pack('>ff', 3.5, -1234.5625))
inputs = [60000 - i * 1001 for i in range(50)]
coils = [i % 3 == 0 for i in range(64)]
discrete = [i % 2 == 1 for i in range(64)]
counts, writes = {}, []


class Modbus(socketserver.BaseRequestHandler):
    def take(self, n):
        data = b''
        while len(data) < n:
            part = self.request.recv(n - len(data))
            if not part: raise ConnectionError
            data += part
        return data

    def handle(self):
        try:
            while True:
                tid, _, size, unit = struct.unpack('>HHHB', self.take(7))
                pdu = self.take(size - 1)
                code, a, b = pdu[0], *struct.unpack('>HH', pdu[1:5])
                counts[code] = counts.get(code, 0) + 1
                if code in (1, 2):
                    bits = (coils if code == 1 else discrete)[a:a + b]
                    packed = bytes(sum(bit << k for k, bit in enumerate(bits[i:i + 8])) for i in range(0, b, 8))
                    answer = bytes([code, len(packed)]) + packed
                elif code in (3, 4):
                    answer = struct.pack(f'>BB{b}H', code, 2 * b, *(holding if code == 3 else inputs)[a:a + b])
                elif code == 5: coils[a] = b == 0xFF00; answer = pdu
                elif code == 6: holding[a] = b; answer = pdu
                elif code == 15:
                    for i in range(b): coils[a + i] = bool(pdu[6 + i // 8] >> (i % 8) & 1)
                    answer = pdu[:5]
                elif code == 16: holding[a:a + b] = struct.unpack(f'>{b}H', pdu[6:6 + 2 * b]); answer = pdu[:5]
                else: answer = bytes([code | 0x80, 1])
                if code in (5, 6, 15, 16): writes.append((code, a, b)); print('server: write', code, a, b, flush=True)
                self.request.sendall(struct.pack('>HHHB', tid, 0, len(answer) + 1, unit) + answer)
        except OSError: pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


server = Server(('127.0.0.1', 15020), Modbus)
threading.Thread(target=server.serve_forever, daemon=True).start()

# The project file format of the app, with a connection that starts by itself
forms = [('Registers', 'HoldingRegisters', 1, 10, 'UInt16'), ('Hex', 'HoldingRegisters', 1, 10, 'Hex'), ('Floats', 'HoldingRegisters', 101, 4, 'FloatingPt'),
         ('Inputs', 'InputRegisters', 1, 10, 'UInt16'), ('Coils', 'Coils', 1, 12, 'Binary'), ('Discrete', 'DiscreteInputs', 1, 12, 'Binary')]
xml = '<?xml version="1.0" encoding="UTF-8"?>\n<OpenModScan>\n<ConnectionDetails ConnectionType="Tcp"><TcpConnectionParams IPAddress="127.0.0.1" ServicePort="15020"/><ModbusProtocolSelections Mode="IP" SlaveResponseTimeOut="1000" NumberOfRetries="1" InterFrameDelay="0" ForceModbus15And16Func="false"/></ConnectionDetails>\n<ConnectionState>Connected</ConnectionState>\n<Forms>\n'
for i, (name, kind, address, length, mode) in enumerate(forms):
    xml += (f'<FormModScan Version="1.12" DisplayMode="Data" DataDisplayMode="{mode}" Codepage="" ByteOrder="Direct"><Window Maximized="0" Minimized="0" Left="{(i % 3) * 400}" Top="{(i // 3) * 300}" Width="390" Height="290"/>'
            f'<DisplayDefinition FormName="{name}" ScanRate="500" DeviceId="1" PointType="{kind}" PointAddress="{address}" AddrSpace="6-Digits" Length="{length}" ZeroBasedAddress="0" HexAddress="0"/></FormModScan>\n')
config = out / 'test.xml'
config.write_text(xml + '</Forms>\n</OpenModScan>\n', 'utf-8')
profile = out / 'test.ini'
profile.write_text(f'[General]\nAutoStart=true\nLanguage=en\nStartUpFile={config.as_posix()}\nWindowGeometry=@Rect(0 30 1260 720)\n', 'utf-8')


def tidy():
    """The Arm64 machine starts with a full-screen window about privacy settings"""
    if os.environ.get('RUNNER_ARCH') == 'ARM64': subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, wsl, WindowsTerminal -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore'])


def picture(name): tidy(); time.sleep(1); ImageGrab.grab().save(out / f'{name}.png')


tidy()
p = subprocess.Popen([str(exe), '--profile', str(profile)], cwd=exe.parent)
time.sleep(15)
assert p.poll() is None, f'OpenModScan ended with code {p.returncode}'
app = Application(backend='uia').connect(process=p.pid)
w = app.top_window(); w.set_focus()
picture('1-values')
check('the app reads with functions 1, 2, 3 and 4', all(counts.get(c, 0) > 3 for c in (1, 2, 3, 4)), counts)


def rows():
    """The lines in each window of the app, by the name of the window"""
    found = {}
    for lst in w.descendants(control_type='List'):
        texts = [i.window_text() for i in lst.descendants(control_type='ListItem')]
        q = lst
        for _ in range(8):
            q = q.parent()
            if q is None: break
            name = next((f[0] for f in forms if q.window_text().startswith(f[0])), None)
            if name: found[name] = texts; break
    return found


def value(text): return text.split('<')[-1].split('>')[0].strip() if '<' in text else text.split(':')[-1].strip()


seen = rows()
for k, v in seen.items(): print(k, v, flush=True)
check('all windows are there', len(seen) == len(forms), list(seen))


def same(name, want):
    got = [value(t) for t in seen.get(name, [])][:len(want)]
    check(f'{name}: the values of the server are shown', got == want, f'{got} {want if got != want else ""}')


same('Registers', [f'{v:05}' if value(seen.get('Registers', ['1'])[0]).startswith('0') else str(v) for v in holding[:10]])
same('Inputs', [str(v) for v in inputs[:10]])
same('Coils', [str(int(v)) for v in coils[:12]])
same('Discrete', [str(int(v)) for v in discrete[:12]])
floats = ' '.join(seen.get('Floats', []))
check('Floats: 3.5 and -1,234.56 are shown', ' 3.5 ' in floats and ' -1,234.56 ' in floats, floats[:200])
hexes = ' '.join(seen.get('Hex', [])).lower()
check('Hex: all values are shown', all(f'{v:04x}' in hexes for v in holding[:10]), hexes[:200])


def dialog(button, title):
    """Clicks a button of the write bar and returns the dialog"""
    for n in range(4):
        tidy(); w.set_focus()
        b = [x for x in w.descendants(control_type='Button') if x.window_text().strip() in (button, title) and x.is_visible()]
        if not b: print('No button', button, [x.window_text() for x in w.descendants(control_type='Button')][:60], flush=True); return None
        b[0].click_input(); time.sleep(3)
        for d in app.windows() + w.descendants(control_type='Window'):
            if d.window_text().lower().startswith(title.lower()[:3]): return d
        print('The dialog is not there yet', [d.window_text() for d in app.windows()], flush=True)


def keys(*codes):
    for k in codes: ctypes.windll.user32.keybd_event(k, ctypes.windll.user32.MapVirtualKeyW(k, 0), 0, 0); time.sleep(0.05)
    for k in reversed(codes): ctypes.windll.user32.keybd_event(k, ctypes.windll.user32.MapVirtualKeyW(k, 0), 2, 0); time.sleep(0.05)


def fill(d, name, text):
    e = [x for x in d.descendants(control_type='Edit') if x.element_info.automation_id.endswith(name)]
    if not e: print('No field', name, [(x.element_info.automation_id, x.window_text()) for x in d.descendants(control_type='Edit')], flush=True); return
    # Key codes with scan codes, because the first keys of pywinauto get lost on the Arm64 machine
    for n in range(10):
        # Other windows of the Arm64 machine can take the keyboard
        tidy(); d.set_focus(); e[0].click_input(); time.sleep(0.5 + n / 2)
        keys(17, 65)
        for c in text: keys(ord(c))
        time.sleep(1)
        if e[0].window_text().lstrip('0') == text: return
    picture('no-keyboard'); sys.exit(f'The keys did not reach the field: {e[0].window_text()} instead of {text}')


def press(d, name):
    b = [x for x in d.descendants() if x.element_info.control_type in ('Button', 'RadioButton') and x.window_text().replace('&', '') == name]
    if not b: print('No button', name, [x.window_text() for x in d.descendants()], flush=True); return
    b[0].click_input(); time.sleep(2)


d = dialog('Write Holding Register', '06: Write Holding Register')
if d:
    fill(d, 'lineEditAddress', '3'); fill(d, 'lineEditValue', '54321'); picture('2-write-register'); press(d, 'OK')
time.sleep(2)
check('06: the server has the new value 54321 in register 3', holding[2] == 54321 and (6, 2, 54321) in writes, holding[:5])
d = dialog('Write Single Coil', '05: Write Single Coil')
if d:
    fill(d, 'lineEditAddress', '2'); press(d, 'On'); picture('3-write-coil'); press(d, 'OK')
time.sleep(2)
check('05: the server has coil 2 switched on', coils[1] is True and (5, 1, 0xFF00) in writes, coils[:5])
seen = rows()
same('Registers', [f'{v:05}' if value(seen.get('Registers', ['1'])[0]).startswith('0') else str(v) for v in holding[:10]])
same('Coils', [str(int(v)) for v in coils[:12]])
picture('4-after-writing')

ctypes.windll.user32.PostMessageW(w.handle, 0x0010, 0, 0)
for _ in range(10):
    if p.poll() is not None: break
    time.sleep(1)
check('the app closes', p.poll() == 0, p.poll())
if p.poll() is None: picture('5-not-closed'); p.kill()
saved = profile.read_text('utf-8', 'replace')
check('the settings are saved', 'Form_6' in saved and '15020' in saved, len(saved))
if bad: sys.exit('Failed: ' + ', '.join(bad))
