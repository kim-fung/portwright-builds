# For tests only. Shows what platform.machine() tells a program about the PC, in new processes, with and without the WMI service that it asks.
import collections, subprocess, sys, sysconfig

def many(n): return dict(collections.Counter(subprocess.run([sys.executable, '-c', 'import platform; print(platform.machine())'], capture_output=True, text=True).stdout.strip() for _ in range(n)))
print('This Python is', sysconfig.get_platform())
print('20 starts:', many(20))
subprocess.run(['powershell', '-Command', 'Set-Service winmgmt -StartupType Disabled; Stop-Service winmgmt -Force'], check=True)
print('5 starts while WMI does not answer:', many(5))
