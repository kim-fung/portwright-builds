# For tests only. Makes sound files in several formats with the GStreamer files of an installed Clementine, lets Clementine play each one, and decodes them again to compare the sound with the original. Also decodes the project's own test files, so that Arm64 and x64 can be compared.
import ctypes, os, pathlib, subprocess, sys, time, urllib.request, wave
import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
exe, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).resolve()
app = exe.parent
(out / 'pcm').mkdir(parents=True, exist_ok=True)
music = out / 'music'; music.mkdir(exist_ok=True)
REF = '374dc7652fe7aa1a6bd91327fa578b0337d28cc2'
bad = []


def check(name, ok, more=''):
    print(('ok      ' if ok else 'FAILED  ') + name, more, flush=True)
    if not ok: bad.append(name)


os.environ.update(GST_PLUGIN_SYSTEM_PATH_1_0='', GST_PLUGIN_PATH_1_0=str(app / 'gstreamer-plugins'), GST_REGISTRY_1_0=str(out / 'registry.bin'), PATH=f'{app};{os.environ["PATH"]}')
os.add_dll_directory(str(app))
gst = ctypes.CDLL(str(app / 'libgstreamer-1.0-0.dll'))
for f in ('gst_parse_launch', 'gst_element_get_bus', 'gst_bus_timed_pop_filtered', 'gst_version_string'): getattr(gst, f).restype = ctypes.c_void_p
gst.gst_element_set_state.argtypes = [ctypes.c_void_p, ctypes.c_int]
gst.gst_element_get_bus.argtypes = gst.gst_object_unref.argtypes = [ctypes.c_void_p]
gst.gst_bus_timed_pop_filtered.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int]
gst.gst_message_parse_error.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
gst.gst_init(None, None)
print(ctypes.string_at(gst.gst_version_string()).decode(), sys.version, flush=True)


def run(line):
    """Runs a GStreamer pipeline to its end. Returns an error text, or '' """
    error = ctypes.c_void_p()
    p = gst.gst_parse_launch(line.encode(), ctypes.byref(error))
    if error.value or not p: return 'cannot build: ' + (ctypes.string_at(ctypes.c_char_p.from_address(error.value + 8).value).decode() if error.value else '')
    bus = gst.gst_element_get_bus(p)
    gst.gst_element_set_state(p, 4)
    m = gst.gst_bus_timed_pop_filtered(bus, 60 * 10**9, 3)
    text = ''
    if not m: text = 'no end after 60 seconds'
    elif ctypes.c_int.from_address(m + 64).value == 2:
        e = ctypes.c_void_p(); gst.gst_message_parse_error(m, ctypes.byref(e), None)
        text = ctypes.c_char_p.from_address(e.value + 8).value.decode('utf-8', 'replace')
    gst.gst_element_set_state(p, 1)
    gst.gst_object_unref(p)
    return text


def decode(src, raw):
    e = run(f'filesrc location="{src.as_posix()}" ! decodebin ! audioconvert dithering=none ! audioresample ! audio/x-raw,format=S16LE,rate=44100,channels=2 ! filesink location="{raw.as_posix()}"')
    return e, (np.fromfile(raw, '<i2').reshape(-1, 2).astype(float) if raw.exists() else np.zeros((0, 2)))


def play(f):
    t = time.time()
    r = subprocess.run([str(exe), '--play-and-exit', '30', str(f)], capture_output=True, timeout=90)
    text = (r.stdout + r.stderr).decode('utf-8', 'replace')
    lines = [x for x in text.splitlines() if any(w in x.lower() for w in ('error', 'playback', 'warn', 'missing'))]
    check(f'Clementine plays {f.name}', r.returncode == 0, f'code {r.returncode}, {time.time() - t:.1f} s')
    print('   ', '\n    '.join(lines[:6]), flush=True)


# 12 seconds: a chord that changes every second, different on the left and right
rate = 44100
t = np.arange(12 * rate) / rate
step = np.floor(t).astype(int)
fade = np.minimum(1, np.minimum(t % 1, 1 - t % 1) * 50)
left = sum(np.sin(2 * np.pi * (220 + 55 * step) * k * t) / k for k in (1, 2, 3)) * fade
right = sum(np.sin(2 * np.pi * (330 + 41 * step) * k * t) / k for k in (1, 2)) * fade
original = np.stack([left, right], 1); original = np.round(original / np.abs(original).max() * 20000)
source = music / 'tone.wav'
with wave.open(str(source), 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate); w.writeframes(original.astype('<i2').tobytes())

formats = {
    'flac': ('flacenc', 90), 'mp3': ('lamemp3enc target=bitrate bitrate=192 cbr=true ! xingmux', 15), 'ogg': ('audioconvert ! vorbisenc quality=0.6 ! oggmux', 15),
    'opus': ('audioresample ! audio/x-raw,rate=48000 ! opusenc bitrate=160000 ! oggmux', 15), 'm4a': ('fdkaacenc bitrate=192000 ! mp4mux', 15), 'wv': ('wavpackenc', 90),
}
table = {}
play(source)
for ext, (encoder, least) in formats.items():
    f = music / f'tone.{ext}'
    e = run(f'filesrc location="{source.as_posix()}" ! wavparse ! audioconvert ! {encoder} ! filesink location="{f.as_posix()}"')
    check(f'write {f.name}', not e and f.exists() and f.stat().st_size > 10000, e or f.stat().st_size)
    if e: continue
    play(f)
    e, sound = decode(f, out / 'pcm' / f'tone-{ext}.raw')
    if e or len(sound) < 10 * rate: check(f'decode {f.name}', False, e or len(sound)); continue
    # Encoders add a little silence at the start: find out how much
    a, b = original[:8 * rate, 0], sound[:8 * rate, 0]
    size = 2 ** 20
    corr = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)))
    shift = int(np.argmax(corr)); shift -= size if shift > size // 2 else 0
    x, y = original[max(0, -shift):], sound[max(0, shift):]
    n = min(len(x), len(y)); x, y = x[:n], y[:n]
    noise = ((x - y) ** 2).sum()
    snr = 200 if noise == 0 else 10 * np.log10((x ** 2).sum() / noise)
    table[ext] = f'{snr:.1f} dB'
    check(f'{f.name} sounds like the original', snr >= least and n > 11.5 * rate, f'{snr:.1f} dB, {n / rate:.2f} s, delay {shift}')
(out / 'quality.txt').write_text('\n'.join(f'{k}: {v}' for k, v in table.items()) + '\n', 'utf-8')

for ext in 'mp3 flac m4a ogg spx wav wma'.split():
    f = music / f'beep.{ext}'
    urllib.request.urlretrieve(f'https://raw.githubusercontent.com/clementine-player/Clementine/{REF}/tests/data/beep.{ext}', f)
    e, sound = decode(f, out / 'pcm' / f'beep-{ext}.raw')
    check(f'decode beep.{ext}', not e and len(sound) > 1000, e or f'{len(sound) / rate:.2f} s')
(out / 'registry.bin').unlink(missing_ok=True)
if bad: sys.exit('Failed: ' + ', '.join(bad))
