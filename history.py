"""In-memory edit snapshots share equal compressed raster tiles across versions."""
import hashlib
import io
import zipfile
import zlib
from weakref import WeakValueDictionary


class Tile:
    def __init__(self,raw):
        self.data = zlib.compress(raw,1)


class Snapshot:
    def __init__(self,project_bytes,pool):
        self.files = {}
        self.size = 0
        with zipfile.ZipFile(io.BytesIO(project_bytes)) as archive:
            for name in archive.namelist():
                pieces = []
                with archive.open(name) as member:
                    while True:
                        raw = member.read(16384)
                        if not raw:
                            break
                        key = hashlib.sha256(raw).digest()
                        tile = pool.get(key)
                        if tile is None:
                            tile = pool[key] = Tile(raw)
                        pieces.append(tile)
                        self.size += len(tile.data)
                self.files[name] = pieces

    def __len__(self):
        return self.size

    def encode(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as archive:
            for name,pieces in self.files.items():
                with archive.open(name,"w") as member:
                    for tile in pieces:
                        member.write(zlib.decompress(tile.data))
        return buf.getvalue()
