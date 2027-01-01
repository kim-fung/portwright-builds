"""Looks in every Arm64 file of an app for the names of the files in a list: as an import, a delayed import or plain text.
Usage: b8-prism-imports.py <list> <app folder>"""
import ctypes, importlib.machinery, pathlib, sys
import pefile
left = [l.strip() for l in open(sys.argv[1], encoding='utf-8') if l.strip()]
app = pathlib.Path(sys.argv[2])
print('Endings that this Python, the same version as in the app, accepts for its modules:', importlib.machinery.EXTENSION_SUFFIXES)
modules = [l for l in left if l.endswith('.pyd')]
print(len(modules), 'of the x64 files are Python modules. With an accepted ending:', [m for m in modules if '.' + m.split('\\')[-1].split('.', 1)[1] in importlib.machinery.EXTENSION_SUFFIXES])
dlls = {l.split('\\')[-1].lower() for l in left if not l.endswith('.pyd')}
print(len(dlls), 'names of DLLs:', ', '.join(sorted(dlls)))
# What Windows gives an Arm64 program that asks for these names and searches the app's folder before its own.
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
kernel32.LoadLibraryW.restype = ctypes.c_void_p
kernel32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32]
kernel32.SetDllDirectoryW(str(app / '_internal'))
system = set()
for name in sorted(dlls):
    handle = kernel32.LoadLibraryW(name)
    if not handle: print(f'  {name}: not loaded, error {ctypes.get_last_error()}'); continue
    path = ctypes.create_unicode_buffer(1000); kernel32.GetModuleFileNameW(handle, path, 1000)
    print(f'  {name}: {path.value}')
    if str(app).lower() not in path.value.lower(): system.add(name)
count = bad = 0
for file in sorted(p for p in app.rglob('*') if p.suffix.lower() in ('.exe', '.dll', '.pyd')):
    data = file.read_bytes()
    pe = pefile.PE(data=data, fast_load=True)
    if pe.FILE_HEADER.Machine != 0xAA64: continue
    count += 1
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'], pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
    for kind in 'IMPORT', 'DELAY_IMPORT':
        for entry in getattr(pe, 'DIRECTORY_ENTRY_' + kind, []):
            if entry.dll.decode().lower() in dlls:
                own = entry.dll.decode().lower() in system
                bad += not own; print(f'{kind}: {file.relative_to(app)} needs {entry.dll.decode()}' + (', which Windows gives it from its own folder' if own else ''))
    low = data.lower()
    for name in sorted(dlls):
        for text in (name, name.removesuffix('.dll')):
            if any(text.encode(e) in low for e in ('ascii', 'utf-16-le')):
                print(f'text: {file.relative_to(app)} contains "{text}"'); break
print(f'{count} Arm64 files read, {bad} imports that would find an x64 file')
sys.exit(bool(bad or not count))
