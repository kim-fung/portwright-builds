# For tests only. Lets Clementine quit while it does something, many times, and writes down how it ended and how long that took.
# Usage: quit.py <name> <folder with clementine and clementine-tagreader> <work folder> <folder with the project's test sounds> <rounds of playing>
# Except for playing, it needs a build with patches/clementine-quit-test.patch, which loads covers, saves a tag and quits when a file tells it to.
import array, collections, json, math, os, pathlib, queue, random, shutil, sqlite3, struct, subprocess, sys, threading, time, wave, zlib

name, folder, work, sounds, rounds = sys.argv[1], *(pathlib.Path(a).resolve() for a in sys.argv[2:5]), int(sys.argv[5])
windows, mac = sys.platform == 'win32', sys.platform == 'darwin'
exe = folder / ('clementine.exe' if windows else 'clementine.app/Contents/MacOS/clementine' if mac else 'clementine')
shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
LIMIT = 45  # seconds to quit, then it counts as hanging
WARNING = 'from another thread'
env = os.environ | {'PATH': f'{folder}{os.pathsep}{os.environ["PATH"]}', 'PW_TEST_FILE': str(work / 'command.txt')}
if windows: config = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Clementine'
elif mac: config = pathlib.Path.home() / 'Library/Application Support/Clementine'
else:
    config = work / 'config'
    env |= {'XDG_CONFIG_HOME': str(config), 'XDG_CACHE_HOME': str(work / 'cache'), 'XDG_DATA_HOME': str(work / 'data'), 'QT_QPA_PLATFORM': 'offscreen'}
template = work / 'template'
busy = []
results = []


def load(on):
    """Keeps all processors busy, which changes the timing"""
    while busy: busy.pop().kill()
    if on: busy.extend(subprocess.Popen([sys.executable, '-c', 'while True: pass']) for _ in range(os.cpu_count()))


class App:
    def __init__(self, *args):
        self.lines, self.seen, self.told = queue.Queue(), [], None
        self.p = subprocess.Popen([str(exe), *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        self.reader = threading.Thread(target=self.read, daemon=True); self.reader.start()

    def read(self):
        for line in self.p.stdout: self.lines.put((time.monotonic(), line.decode('utf-8', 'replace').rstrip()))

    def wait_for(self, text, count=1, limit=60):
        """Returns when a line with this text came for the count-th time"""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            try: when, line = self.lines.get(timeout=0.05)
            except queue.Empty:
                if self.p.poll() is not None and self.lines.empty(): return None
                continue
            self.seen.append(line)
            if text in line:
                count -= 1
                if count <= 0: return when
        return None

    def tell(self, *lines):
        part = work / 'command.part'
        part.write_text('\n'.join(lines) + '\n', 'utf-8', newline='\n'); part.replace(work / 'command.txt')
        if 'quit' in lines: self.told = time.monotonic()

    def end(self, since=None):
        """Waits for the end. Returns the exit code or 'hangs', and the seconds since the app was told to quit"""
        try: code = self.p.wait(LIMIT); done = time.monotonic()
        except subprocess.TimeoutExpired: self.p.kill(); self.p.wait(); code, done = 'hangs', time.monotonic()
        self.reader.join(10)
        while not self.lines.empty():
            when, line = self.lines.get(); self.seen.append(line)
            if since is None and 'PW quits' in line: since = when
        # Two processes that write at once can garble the line
        since = since or self.told
        if since is None: return f'{code}, and never told to quit', 0
        return code, done - since


def fresh():
    shutil.rmtree(config, ignore_errors=True)
    if template.exists(): shutil.copytree(template, config)
    (work / 'command.txt').unlink(missing_ok=True)


def note(what, app, code, seconds, more=''):
    warnings = sum(WARNING in s for s in app.seen)
    # An error of its own, which was there before: the scan's thread can take longer than the 5 seconds that Library waits for it
    watcher = code != 0 and any("Destroyed while thread 'Library watcher'" in s for s in app.seen)
    if watcher: more = (more + ' Library watcher still running').strip()
    results.append({'what': what, 'busy': bool(busy), 'code': code, 'seconds': seconds, 'warnings': warnings, 'more': more})
    if code == 0 and seconds > 3:
        print(f'--- SLOW {what}, busy: {bool(busy)}, {seconds:.1f} s')
        print('\n'.join('    ' + s[:160] for s in app.seen[-400:] if any(x in s for x in ('PW quits', 'Closing worker', 'Killing worker', 'setPriority'))), flush=True)
    if code != 0 or more.startswith('BROKEN'):
        print(f'--- {what}, busy: {bool(busy)}, code {hex(code & 0xffffffff) if isinstance(code, int) else code}, {seconds:.1f} s {more}')
        print('\n'.join('    ' + s[:220] for s in app.seen[-8:]), flush=True)


def tag(frames):
    size = len(frames)
    return b'ID3\x03\x00\x00' + bytes([(size >> s) & 127 for s in (21, 14, 7, 0)]) + frames


def frame(kind, data): return kind + struct.pack('>I', len(data)) + b'\0\0' + data


def without_tag(data):
    if data[:3] != b'ID3': return data
    n = 0
    for b in data[6:10]: n = n << 7 | b
    return data[10 + n:]


# A first start makes the settings and the database
fresh()
a = App(); ready = a.wait_for('PW is ready')
if ready: time.sleep(5); a.tell('quit')
code, seconds = a.end()
print('First start:', 'ready' if ready else 'NOT READY', code, f'{seconds:.1f} s')
if not ready: print('\n'.join(a.seen[-60:])); sys.exit('Clementine did not start')
shutil.copytree(config, template)
database = next(template.rglob('clementine.db'))
print('Database:', database.relative_to(template), flush=True)

# 1. Quit while a 12-second file plays: the project's own --play-and-exit quits 3 seconds after the start
music = work / 'music'; music.mkdir()
rate = 44100
chord = array.array('h', (int(6000 * (math.sin(440 * math.tau * n / rate) + math.sin(554 * math.tau * n / rate))) for n in range(12 * rate)))
for n in range(3):
    with wave.open(str(music / f'chord{n}.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(chord.tobytes())
for n in range(rounds):
    load(n % 2)
    for f in sorted(music.iterdir()):
        fresh(); a = App('--play-and-exit', '60', f)
        began = a.wait_for('Playback started', limit=70)
        note('play', a, *a.end(since=began + 3 if began else None))

# 2. Quit right after the start, and a little later
for n in range(6):
    load(n % 2)
    for delay in (0, 0.1, 0.3, 1):
        fresh(); a = App() if delay else None
        if not delay: (work / 'command.txt').write_text('quit\n', newline='\n'); a = App()
        elif a.wait_for('PW is ready'): time.sleep(delay); a.tell('quit')
        note('start', a, *a.end())

# 3. Quit during a library scan: 6000 songs that the library hasn't seen yet
library = work / 'library'
beep = without_tag((sounds / 'beep.mp3').read_bytes())
for n in range(6000):
    d = library / f'album {n // 20}'; d.mkdir(parents=True, exist_ok=True)
    (d / f'{n}.mp3').write_bytes(tag(frame(b'TIT2', b'\0Song %d' % n) + frame(b'TALB', b'\0Album %d' % (n // 20))) + beep)
plain = work / 'plain'; shutil.copytree(template, plain)
db = sqlite3.connect(database); db.execute('INSERT INTO directories (path, subdirs) VALUES (?, 1)', (library.as_posix(),)); db.commit(); db.close()
for n in range(12):
    load(n % 2); fresh(); a = App()
    a.wait_for('Reading tags from', count=10 + 20 * (n // 2), limit=40); a.tell('quit'); result = a.end()
    read = sum('Reading tags from' in s for s in a.seen)
    note('scan' if 0 < read < 6000 else 'scan (NOT SCANNING)', a, *result)
shutil.rmtree(template); shutil.copytree(plain, template)

# 4. Quit while covers load from the songs themselves: 400 covers with 3 MB each
random.seed(1)
rows = b''.join(b'\0' + random.randbytes(3000) for _ in range(1000))
chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1000, 1000, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows, 1)) + chunk(b'IEND', b'')
covered = work / 'cover.mp3'; covered.write_bytes(tag(frame(b'TIT2', b'\0Cover') + frame(b'APIC', b'\0image/png\0\x03\0' + png)) + beep)
for n in range(12):
    load(n % 2); fresh(); a, found = App(), None
    if a.wait_for('PW is ready'):
        time.sleep(4); a.tell(*[f'cover\t{covered.as_posix()}'] * 400)
        found = a.wait_for('Waiting on ID', count=5 + n); a.tell('quit')
    note('covers' if found else 'covers (NOT LOADING)', a, *a.end())

# 5. Quit while a tag is written. The file has no room for the new tag, so all of its 700 MB have to move
block = random.randbytes(1 << 20)
big = work / 'big.mp3'
with open(big, 'wb') as f:
    f.write(tag(frame(b'TIT2', b'\0Old')) + beep)
    for n in range(700): f.write(struct.pack('>I', n) + block[4:])
    f.write(beep)
audio = big.stat().st_size - len(tag(frame(b'TIT2', b'\0Old')))


def check(f):
    """Is the sound the same as before, and is the tag the old or the new one? TagLib also adds 128 bytes with a second tag at the end"""
    with open(f, 'rb') as new, open(big, 'rb') as old:
        head = new.read(1 << 16)
        if head[:3] != b'ID3': return 'BROKEN: no tag'
        title = 'new' if b'A new title' in head or 'A new title'.encode('utf-16-le') in head else 'old' if b'Old' in head else 'unknown'
        new.seek(10 + sum(b << s for b, s in zip(head[6:10], (21, 14, 7, 0))))
        old.seek(big.stat().st_size - audio)
        place = 0
        while place < audio:
            x, y = new.read(min(1 << 20, audio - place)), old.read(min(1 << 20, audio - place))
            if x != y: return f'BROKEN: the sound is wrong, {title} tag'
            place += len(y)
        rest = new.read()
    return f'intact, {title} tag' if not rest or len(rest) == 128 and rest[:3] == b'TAG' else f'BROKEN: {len(rest)} extra bytes at the end, {title} tag'


for delay in (None, 0, 0.1, 0.3, 0.1, 0.3, 0.6, 1, 0.3, 0.6):
    load(False); fresh(); song = work / 'song.mp3'; shutil.copyfile(big, song); a = App()
    began = a.wait_for('PW is ready') and (time.sleep(4) or a.tell(f'save\t{song.as_posix()}') or a.wait_for('Saving tags to'))
    if delay is None:
        done = a.wait_for('PW saved', limit=120); print(f'A tag is written in {done - began:.2f} s' if began and done else 'The tag was NOT WRITTEN', flush=True)
    else: time.sleep(delay)
    a.tell('quit'); result = a.end(); time.sleep(1)
    note('tag, after it was written' if delay is None else 'tag', a, *result, check(song))
load(False)

groups = collections.OrderedDict()
for r in results: groups.setdefault((r['what'], r['busy']), []).append(r)
print(f'\n##### {name}')
for (what, loaded), rs in groups.items():
    times = sorted(r['seconds'] for r in rs if r['code'] != 'hangs')
    codes = collections.Counter(str(r['code']) if r['code'] in (0, 'hangs') or isinstance(r['code'], str) else hex(r['code'] & 0xffffffff) for r in rs)
    more = collections.Counter(r['more'] for r in rs if r['more'])
    print(f'RESULT {name} | {what} | {"busy" if loaded else "idle"} | {len(rs)} tries | codes {dict(codes)} | quits in {times[len(times) // 2] if times else 0:.2f} s, at most {times[-1] if times else 0:.2f} s | {sum(r["warnings"] for r in rs)} warnings {dict(more) if more else ""}')
pathlib.Path(f'quit-{name}.json').write_text(json.dumps(results, indent=1))
