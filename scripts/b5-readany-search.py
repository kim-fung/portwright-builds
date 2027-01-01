# Tries the vector search query of ReadAny (packages/app/src-tauri/src/vector/mod.rs) and other ways to write it.
import math, sqlite3, struct, sqlite_vec

db = sqlite3.connect(':memory:')
db.enable_load_extension(True)
sqlite_vec.load(db)
print('SQLite', sqlite3.sqlite_version, 'sqlite-vec', db.execute('SELECT vec_version()').fetchone()[0])
db.execute('CREATE TABLE id_mapping (rowid INTEGER PRIMARY KEY AUTOINCREMENT, chunk_id TEXT UNIQUE NOT NULL, book_id TEXT NOT NULL)')
db.execute('CREATE VIRTUAL TABLE vec_embeddings USING vec0(embedding float[2])')
db.execute('CREATE INDEX idx_id_mapping_book ON id_mapping(book_id)')
blob = lambda degrees: struct.pack('2f', math.cos(math.radians(degrees)), math.sin(math.radians(degrees)))
# Unit vectors. Every chunk of "other" is closer to the query (0 degrees) than the chunks of "mine".
for book, angles in (('other', range(1, 11)), ('mine', (15, 30, 60, 90))):
    for a in angles:
        row = db.execute('INSERT INTO id_mapping(chunk_id, book_id) VALUES (?, ?)', (f'{book}-{a}', book)).lastrowid
        db.execute('INSERT INTO vec_embeddings(rowid, embedding) VALUES (?, ?)', (row, blob(a)))

join = 'SELECT m.chunk_id, v.distance FROM vec_embeddings v JOIN id_mapping m ON v.rowid = m.rowid WHERE v.embedding MATCH ? AND '
def run(name, sql, *args):
    try: result = [(c, round(d, 3)) for c, d in db.execute(sql, args)]
    except sqlite3.Error as e: result = str(e)
    print(f'{name}: {result}')
    return result

limit = "A LIMIT or 'k = ?' constraint is required on vec0 knn queries."
assert run('the query of the app', join + 'm.book_id = ? ORDER BY v.distance LIMIT ?', blob(0), 'mine', 3) == limit
assert run('with +m.book_id, as in #862', join + '+m.book_id = ? ORDER BY v.distance LIMIT ?', blob(0), 'mine', 3) == limit
assert run('with k = ?', join + 'k = ? AND m.book_id = ? ORDER BY v.distance', blob(0), 3, 'mine') == []
good = run('with k = ? and the rowids of the book', join + 'k = ? AND v.rowid IN (SELECT rowid FROM id_mapping WHERE book_id = ?) ORDER BY v.distance', blob(0), 3, 'mine')
assert [c for c, _ in good] == ['mine-15', 'mine-30', 'mine-60'], good
for (chunk, distance), angle in zip(good, (15, 30, 60)):
    print(f'{chunk}: cosine similarity {math.cos(math.radians(angle)):.3f}, distance {distance}, kept by "score >= 0.3": {distance >= 0.3}')
