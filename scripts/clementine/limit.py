# For tests only. Runs a program with a limit in seconds, because macOS has no "timeout".
import subprocess, sys

try: sys.exit(subprocess.run(sys.argv[2:], timeout=int(sys.argv[1])).returncode)
except subprocess.TimeoutExpired: sys.exit('The program hangs')
