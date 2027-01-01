# For tests only. Shows what platform.machine() tells a program about the PC, in new processes, with and without the WMI service that it asks.
import collections, subprocess, sys, sysconfig
code = '''import platform, sys
try: platform._wmi_query("SELECT Architecture FROM Win32_Processor"); wmi = "WMI answers"
except Exception as e: wmi = "WMI fails: " + repr(e)
import importlib; importlib.reload(platform); print(platform.machine(), "|", wmi)'''
def many(n): return dict(collections.Counter(subprocess.run([sys.executable, '-c', code], capture_output=True, text=True).stdout.strip() for _ in range(n)))
print('This Python is', sysconfig.get_platform())
print('20 starts:', many(20))
subprocess.run(['powershell', '-Command', 'Set-Service winmgmt -StartupType Disabled; Stop-Service winmgmt -Force'], check=False)
print('5 starts with WMI stopped:', many(5))
