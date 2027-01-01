"""Adds two feeds to a new RSS Guard database, or checks that the app has read them, opened an article and asked for the video."""
import os
import re
import sqlite3
import sys

DB = r'C:\rssdata\database\database.db'
CONFIG = r'C:\rssdata\config\config.ini'
TITLE = 'Příliš žluťoučký kůň'
FEEDS = (('Local feed (windows-1250)', 'http://127.0.0.1:8123/feed.xml', '{"type": 1, "encoding": "windows-1250"}'),
         ('GitHub over HTTPS', 'https://github.com/martinrotter/rssguard/releases.atom', '{"type": 3}'))

if sys.argv[1:] == ['serve']:
    import functools
    import http.server

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            with open(r'C:\rssserver.txt', 'a', encoding='utf-8') as log:
                log.write(args[0] % args[1:] + '\n')

    http.server.ThreadingHTTPServer(('127.0.0.1', 8123), functools.partial(Handler, directory=r'C:\rssfeed')).serve_forever()

if sys.argv[1:] == ['check']:
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    rows = db.execute('select feed, title, length(contents) from Messages order by feed, id').fetchall()
    sys.stdout.reconfigure(encoding='utf-8')
    for row in rows:
        print(row)
    local = [title for feed, title, _ in rows if feed == 1]
    remote = [title for feed, title, _ in rows if feed == 2]
    print(len(local), 'local and', len(remote), 'HTTPS articles')
    opened = db.execute('select count(*) from Messages where feed = 1 and is_read = 1').fetchone()[0]
    played = 'GET /test.mp4' in open(r'C:\rssserver.txt', encoding='utf-8', errors='replace').read()
    print('article opened:', bool(opened), '- video requested:', played)
    sys.exit(0 if TITLE in local and remote and opened and played else 1)

os.makedirs(r'C:\rssfeed', exist_ok=True)
with open(r'C:\rssfeed\feed.xml', 'w', encoding='windows-1250') as file:
    file.write(f'''<?xml version="1.0" encoding="windows-1250"?>
<rss version="2.0"><channel><title>Local feed</title><link>http://127.0.0.1:8123/</link><description>Test</description>
<item><title>{TITLE}</title><link>http://127.0.0.1:8123/test.mp4</link><guid>1</guid><pubDate>Thu, 31 Dec 2026 10:00:00 GMT</pubDate>
<description><![CDATA[<h1>{TITLE}</h1><p>úpěl ďábelské ódy. <b>Bold</b> and <i>italic</i>.</p><table border="1"><tr><td>one</td><td>two</td></tr></table>]]></description></item>
<item><title>Second article</title><link>http://127.0.0.1:8123/2</link><guid>2</guid><pubDate>Thu, 31 Dec 2026 09:00:00 GMT</pubDate><description>Text</description></item>
</channel></rss>''')

db = sqlite3.connect(DB)
print('accounts before:', db.execute('select id, type from Accounts').fetchall())
account = db.execute("select id from Accounts where type = 'std-rss'").fetchone()
if not account:
    db.execute("insert into Accounts(id, ordr, type) values(1, 0, 'std-rss')")
    account = (1,)
db.execute('delete from Feeds')
for number, (title, source, data) in enumerate(FEEDS, 1):
    db.execute('insert into Feeds(id, ordr, title, date_created, category, source, update_type, account_id, custom_id, custom_data) '
               'values(?, ?, ?, 0, -1, ?, 1, ?, ?, ?)', (number, number - 1, title, source, account[0], str(number), data))
db.commit()
db.close()

text = open(CONFIG, encoding='utf-8').read() if os.path.exists(CONFIG) else ''
for group, values in (('feeds', ('feeds_update_on_startup=true', 'feeds_update_on_startup_delay=5',
                                 'restore_last_selected_item=true', f'last_selected_item={account[0]}-4-1')),
                      ('main', ('first_run=false', 'update_on_start=false'))):
    for value in values:
        text = re.sub(r'(?m)^' + value.split('=')[0] + r'=.*\n?', '', text)
    block = '\n'.join((f'[{group}]',) + values) + '\n'
    text = text.replace(f'[{group}]\n', block, 1) if f'[{group}]\n' in text else text + '\n' + block
os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
open(CONFIG, 'w', encoding='utf-8').write(text)
print(text)
