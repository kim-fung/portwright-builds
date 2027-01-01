# For tests only. Runs inside the Python of a built FastFlix: downloads FFmpeg with the app's own code and turns a PGS subtitle into text with its OCR.
import os, platform, subprocess, sys, sysconfig
from pathlib import Path
from types import SimpleNamespace as NS
from PySide6 import QtCore, QtWidgets
import cv2, numpy, psutil, PySide6

sup, tesseract = Path(sys.argv[1]), sys.argv[2]
print('Python', platform.python_version(), sysconfig.get_platform(), '| OpenCV', cv2.__version__, '| psutil', psutil.__version__, '| NumPy', numpy.__version__, '| PySide6', PySide6.__version__)
p = psutil.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); p.suspend(); state = p.status(); p.resume(); p.kill()
print('psutil can pause a process:', state); assert state == psutil.STATUS_STOPPED
app = QtWidgets.QApplication([])
from fastflix import program_downloads
from fastflix.models.config import find_ffmpeg_file
from fastflix.widgets.background_tasks import ExtractSubtitleSRT
program_downloads.message = lambda text, **_: print('Message:', text)
quiet = NS(emit=lambda *_: None, connect=lambda *_: None)
program_downloads.grab_stable_ffmpeg(quiet, quiet)
for name in ('ffmpeg', 'ffprobe'):
    print(name, '->', find_ffmpeg_file(name))
print(subprocess.run([str(find_ffmpeg_file('ffmpeg')), '-version'], capture_output=True, text=True).stdout.splitlines()[0])

class Main(QtWidgets.QWidget):
    thread_logging_signal = QtCore.Signal(str)
main = Main(); main.thread_logging_signal.connect(lambda s: print('  ', s))
config = NS(tesseract_path=tesseract, pgs_ocr_available=True, mkvmerge_path=None)
task = ExtractSubtitleSRT(NS(fastflix=NS(config=config)), main, 0, None, 'eng', use_ocr=True)
task._check_pgsrip_dependencies = lambda: True
assert task._convert_sup_to_srt(str(sup)), 'The OCR failed'
text = sup.with_suffix('.srt').read_text('utf-8'); print(text)
missing = [t for t in sys.argv[3:] if t not in text]
print('Lines that the OCR did not read exactly:', missing); sys.exit(bool(missing))
