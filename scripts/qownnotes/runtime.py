"""Which C++ runtime files do the programs in a folder need, and are they in the folder?"""
import os, sys
import pefile

need, have, machines = {}, set(), {}
for root, _, files in os.walk(sys.argv[1]):
    for name in files:
        if name.lower().endswith(('.dll', '.exe')):
            have.add(name.lower())
            pe = pefile.PE(os.path.join(root, name), fast_load=True)
            machines.setdefault(hex(pe.FILE_HEADER.Machine), []).append(name)
            pe.parse_data_directories([1])
            for entry in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
                dll = entry.dll.decode().lower()
                if dll.startswith(('msvcp', 'vcruntime', 'concrt', 'icu')):
                    need.setdefault(dll, []).append(name)
for machine, names in machines.items():
    print(f'{machine}: {len(names)} files', '' if len(names) > 9 else names)
for dll, names in sorted(need.items()):
    print(f'{dll}: needed by {len(names)} files, for example {names[0]};', 'in the ZIP' if dll in have else 'NOT in the ZIP')
