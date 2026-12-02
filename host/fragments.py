"""Transport-neutral bounded reassembly for future serial/BLE adapters.

This does not implement a radio driver. Authenticate completed protocol frames
with the existing session protocol before accepting their contents.
"""
import time

class Reassembler:
    def __init__(self, limit=8192, timeout=5):
        self.limit=limit; self.timeout=timeout; self.reset()
    def reset(self):
        self.identity=None; self.data=bytearray(); self.total=0; self.deadline=0
    def feed(self, identity, offset, total, chunk):
        now=time.monotonic()
        if self.identity is not None and now>self.deadline:self.reset()
        if not isinstance(chunk,bytes) or not chunk or not 0<total<=self.limit or offset<0 or offset+len(chunk)>total:
            self.reset();raise ValueError('Fragment bounds')
        if self.identity is None:
            if offset!=0:raise ValueError('First fragment must start at zero')
            self.identity=identity;self.total=total;self.deadline=now+self.timeout
        if identity!=self.identity or total!=self.total or offset!=len(self.data):
            self.reset();raise ValueError('Conflicting, duplicate or out-of-order fragment')
        self.data.extend(chunk)
        if len(self.data)==self.total:
            result=bytes(self.data);self.reset();return result
        return None
