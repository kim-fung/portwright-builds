"""Runs the four gh-gei tools against a stand-in server on this machine. No real account or token, nothing is migrated.

usage: b8-gei.py <folder with the EXE files> <amd64|arm64> <folder for the results>
"""
import http.server
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import urllib.parse

bins, arch, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2], pathlib.Path(sys.argv[3]).resolve()
out.mkdir(parents=True, exist_ok=True)
ARCHIVE = bytes(range(256)) * 4096 * 7  # 7 MiB, so that the upload is split into parts
seen, parts, state = [], [], {'polls': 0, 'archives': 0}


class Server(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, data, status=200, headers=()):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/octet-stream' if isinstance(data, bytes) else 'application/json')
        self.send_header('Content-Length', str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def handle_all(self):
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        url = urllib.parse.urlsplit(self.path)
        path, query = urllib.parse.unquote(url.path), url.query
        seen.append(f'{self.command} {path}')
        m = self.command
        # GitHub Enterprise Server, the source
        if path == '/api/v3/meta':
            return self.reply({'installed_version': '3.15.0'})
        if path == '/api/v3/orgs/source/repos':
            return self.reply([{'name': 'gärten', 'visibility': 'private'}, {'name': 'tools', 'visibility': 'public'}])
        if path == '/api/v3/orgs/source/migrations' and m == 'POST':
            state['archives'] += 1
            return self.reply({'id': state['archives']})
        if re.fullmatch(r'/api/v3/orgs/source/migrations/\d+', path):
            return self.reply({'state': 'exported'})
        if re.fullmatch(r'/api/v3/orgs/source/migrations/\d+/archive', path):
            return self.reply(f'{base}/archive.tar.gz'.encode(), 302, [('Location', f'{base}/archive.tar.gz')])
        if path == '/archive.tar.gz':
            return self.reply(ARCHIVE)
        # GitHub, the target
        if path == '/target/repos/dest/tools':
            return self.reply({'message': 'Not Found'}, 404)
        if path == '/target/orgs/dest':
            return self.reply({'login': 'dest'})
        if path == '/target/graphql':
            text = json.loads(body)
            q = text['query']
            if 'startRepositoryMigration' in q:
                state['start'] = text['variables']
                return self.reply({'data': {'startRepositoryMigration': {'repositoryMigration': {'id': 'RM_1'}}}})
            if 'createMigrationSource' in q:
                return self.reply({'data': {'createMigrationSource': {'migrationSource': {'id': 'MS_1'}}}})
            if 'organization(login' in q:
                return self.reply({'data': {'organization': {'id': 'O_1', 'databaseId': 42, 'name': 'dest', 'login': 'dest'}}})
            if 'node(id' in q:
                state['polls'] += 1
                return self.reply({'data': {'node': {
                    'state': 'IN_PROGRESS' if state['polls'] == 1 else 'SUCCEEDED', 'repositoryName': 'tools',
                    'warningsCount': 0, 'failureReason': '', 'migrationLogUrl': 'https://example.com/log'}}})
        if path == '/uploads/organizations/42/gei/archive/blobs/uploads':
            if m == 'POST':
                parts.append(b'')
                return self.reply({}, 202, [('Location', '/uploads/organizations/42/gei/archive/blobs/uploads?part=1')])
            if m == 'PATCH':
                parts[-1] += body
                return self.reply({}, 202, [('Location', '/uploads/organizations/42/gei/archive/blobs/uploads?part=2')])
            if m == 'PUT':
                return self.reply({'uri': f'gei://archive/{len(parts)}'}, 201 if False else 200)
        # Bitbucket Server
        if path == '/bbs/rest/api/1.0/projects':
            return self.reply({'isLastPage': True, 'values': [{'id': 1, 'key': 'GAR', 'name': 'Gärten, groß'}, {'id': 2, 'key': 'EMPTY', 'name': 'Empty'}]})
        if path == '/bbs/rest/api/1.0/projects/GAR/repos':
            if 'start=0' in query:
                return self.reply({'isLastPage': False, 'nextPageStart': 1, 'values': [{'id': 1, 'slug': 'one', 'name': 'One'}]})
            return self.reply({'isLastPage': True, 'values': [{'id': 2, 'slug': 'two', 'name': 'Two, 2'}]})
        if path == '/bbs/rest/api/1.0/projects/EMPTY/repos':
            return self.reply({'isLastPage': True, 'values': []})
        if re.fullmatch(r'/bbs/rest/api/1.0/projects/GAR/repos/[^/]+/commits', path):
            return self.reply({'values': [{'authorTimestamp': 1767225600000 + 54321000}]})
        if re.fullmatch(r'/bbs/rest/api/1.0/projects/GAR/repos/[^/]+/pull-requests', path):
            return self.reply({'isLastPage': True, 'values': [{'id': 1, 'name': 'a'}, {'id': 2, 'name': 'b'}]})
        if re.fullmatch(r'/bbs/rest/api/1.0/projects/GAR/repos/[^/]+', path):
            return self.reply({'archived': 'two' in path.lower()})
        if re.fullmatch(r'/bbs/projects/GAR/repos/[^/]+/sizes', path):
            return self.reply({'repository': 18446744073709551615, 'attachments': 12})
        # GitLab
        if path == '/gitlab/api/v4/version':
            return self.reply({'version': '18.1.0', 'enterprise': True})
        if path == '/gitlab/api/v4/groups':
            return self.reply([{'id': 1, 'full_path': 'team/gärten', 'name': 'Gärten, groß'}])
        if path == '/gitlab/api/v4/groups/team/gärten/projects':
            return self.reply([{'id': 1, 'path': 'one', 'name': 'One', 'archived': False}, {'id': 2, 'path': 'two', 'name': 'Two', 'archived': True}])
        if re.fullmatch(r'/gitlab/api/v4/projects/team/gärten/(one|two)/repository/commits', path):
            if 'two' in path:
                return self.reply({'message': '404'}, 404)
            return self.reply([{'committed_date': '2026-03-04T15:06:07.000+02:00'}])
        if re.fullmatch(r'/gitlab/api/v4/projects/team/gärten/(one|two)/merge_requests', path):
            return self.reply([], headers=[('X-Total', '7')])
        if re.fullmatch(r'/gitlab/api/v4/projects/team/gärten/(one|two)', path):
            return self.reply({'archived': False, 'statistics': {'repository_size': 9007199254740993, 'uploads_size': 5}})
        # Azure DevOps
        if path == '/ado/org/_apis/projects':
            return self.reply({'value': [{'name': 'Gärten'}]})
        if path == '/ado/org/Gärten/_apis/git/repositories':
            return self.reply({'value': [{'id': 'a', 'name': 'One', 'size': '5', 'isDisabled': 'false'}, {'id': 'b', 'name': 'Old', 'size': '5', 'isDisabled': 'true'}]})
        seen[-1] += '  <- NO ANSWER'
        self.reply({'message': 'stand-in has no answer'}, 501)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = handle_all


httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 8765), Server)
base = 'http://127.0.0.1:8765'
threading.Thread(target=httpd.serve_forever, daemon=True).start()

env = {k: v for k, v in os.environ.items() if not re.search('TOKEN|_PAT$', k)}
env |= {'GH_PAT': 'not-a-token', 'GH_SOURCE_PAT': 'not-a-token', 'ADO_PAT': 'not-a-token', 'GITLAB_PAT': 'not-a-token',
        'BBS_USERNAME': 'someone', 'BBS_PASSWORD': 'not-a-password', 'GITHUB_OWNED_STORAGE_MULTIPART_MEBIBYTES': '5'}
target = ['--target-api-url', f'{base}/target', '--target-uploads-url', f'{base}/uploads', '--use-github-storage']
runs = {
    'gei-script': ('gei', ['generate-script', '--github-source-org', 'source', '--github-target-org', 'dest', '--ghes-api-url', f'{base}/api/v3', *target]),
    'gei-migrate': ('gei', ['migrate-repo', '--github-source-org', 'source', '--source-repo', 'tools', '--github-target-org', 'dest', '--target-repo', 'tools', '--ghes-api-url', f'{base}/api/v3', *target]),
    'bbs2gh-script': ('bbs2gh', ['generate-script', '--bbs-server-url', f'{base}/bbs', '--github-org', 'dest', *target]),
    'bbs2gh-inventory': ('bbs2gh', ['inventory-report', '--bbs-server-url', f'{base}/bbs']),
    'gl2gh-script': ('gl2gh', ['generate-script', '--gitlab-server-url', f'{base}/gitlab', '--github-org', 'dest', *target]),
    'gl2gh-inventory': ('gl2gh', ['inventory-report', '--gitlab-server-url', f'{base}/gitlab']),
    'ado2gh-script': ('ado2gh', ['generate-script', '--ado-server-url', f'{base}/ado', '--ado-org', 'org', '--github-org', 'dest']),
}
bad = []
for name, (tool, args) in runs.items():
    folder = out / name
    folder.mkdir(exist_ok=True)
    seen.clear()
    p = subprocess.run([str(bins / f'{tool}-windows-{arch}.exe'), *args], cwd=folder, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
    print(f'===== {name}: exit {p.returncode}\n{p.stdout}{p.stderr}')
    # what changes from run to run: times, and the check for a newer version
    text = re.sub(r'\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\]', '[time]', p.stdout)
    text = re.sub(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d', 'time', text)
    text = text.replace(f'windows-{arch}', 'windows')
    text = '\n'.join(l for l in text.splitlines() if 'version of the' not in l and 'Please update' not in l and 'githubstatus' not in l)
    (folder / 'output.txt').write_text(f'exit {p.returncode}\n{text}\n', encoding='utf-8')
    (folder / 'requests.txt').write_text('\n'.join(seen) + '\n', encoding='utf-8')
    for log in folder.glob('*.log'):
        log.unlink()
    if p.returncode or 'NO ANSWER' in '\n'.join(seen) or '[ERROR]' in p.stdout:
        bad.append(name)
        print('\n'.join(seen))

files = sorted(str(f.relative_to(out)) for f in out.rglob('*') if f.is_file())
print('\n'.join(files))
assert not bad, bad
for f in ('gei-script/migrate.ps1', 'bbs2gh-script/migrate.ps1', 'gl2gh-script/migrate.ps1', 'ado2gh-script/migrate.ps1',
          'bbs2gh-inventory/repos.csv', 'gl2gh-inventory/projects.csv'):
    assert (out / f).stat().st_size, f
assert len(parts) == 2 and all(p == ARCHIVE for p in parts), [len(p) for p in parts]
assert state['polls'] == 2 and state['start']['gitArchiveUrl'] == 'gei://archive/1', state
print('Both archives arrived byte for byte, in parts. The stand-in migration was started and finished.')
