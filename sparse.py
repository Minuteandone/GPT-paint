"""Optional sparse RGBA backing for mostly transparent layers."""
class SparseRaster:
    block_size = 4096

    def __init__(self,raw):
        self.length = len(raw)
        self.blocks = {i//self.block_size:bytearray(raw[i:i+self.block_size])
                       for i in range(0,len(raw),self.block_size) if any(raw[i:i+self.block_size])}

    def __len__(self):
        return self.length

    def __bytes__(self):
        return bytes(self.copy())

    def copy(self):
        out = bytearray(self.length)
        for n,block in self.blocks.items():
            offset = n*self.block_size
            out[offset:offset+len(block)] = block
        return out

    def __getitem__(self,key):
        if isinstance(key,int):
            if key<0:
                key += self.length
            if not 0<=key<self.length:
                raise IndexError(key)
            n,i = divmod(key,self.block_size)
            return self.blocks[n][i] if n in self.blocks else 0
        start,stop,step = key.indices(self.length)
        if step!=1:
            return bytearray(self[i] for i in range(start,stop,step))
        out = bytearray(max(0,stop-start))
        for n in range(start//self.block_size,(stop+self.block_size-1)//self.block_size):
            if n in self.blocks:
                offset = n*self.block_size
                a,b = max(offset,start),min(offset+self.block_size,stop)
                out[a-start:b-start] = self.blocks[n][a-offset:b-offset]
        return out

    def __setitem__(self,key,value):
        if isinstance(key,int):
            if key<0:
                key += self.length
            if not 0<=key<self.length:
                raise IndexError(key)
            key,value = slice(key,key+1),bytes([value])
        start,stop,step = key.indices(self.length)
        if step!=1 or len(value)!=stop-start:
            raise ValueError("Sparse pixel writes must preserve size")
        for n in range(start//self.block_size,(stop+self.block_size-1)//self.block_size):
            offset = n*self.block_size
            a,b = max(offset,start),min(offset+self.block_size,stop)
            segment = value[a-start:b-start]
            if n not in self.blocks:
                if not any(segment):
                    continue
                self.blocks[n] = bytearray(min(self.block_size,self.length-offset))
            self.blocks[n][a-offset:b-offset] = segment
            if not any(segment) and not any(self.blocks[n]):
                del self.blocks[n]
