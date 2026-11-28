import json

from archive.releases import ReleaseSnapshot


class UnknownRelease(LookupError):
    pass


def lookup_release(db, release_id):
    row = db.execute('SELECT snapshot FROM releases WHERE id = ?', (release_id,)).fetchone()
    if row is None:
        raise UnknownRelease('找不到定样')
    data = json.loads(row['snapshot'])
    return ReleaseSnapshot(release_id, data['proof'], tuple(data['repairs']))
