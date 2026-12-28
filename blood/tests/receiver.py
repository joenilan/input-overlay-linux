"""Independent loopback-only receiver for the Xvfb synthetic test."""
import base64, hashlib, socket, struct, os, time, select
from pathlib import Path
home=Path.home()
def frame(f):
    head=f.read(2)
    if not head: return 0,b''
    op,n=head
    assert n&128 and op&128
    n &= 127
    if n==126: n=int.from_bytes(f.read(2),'big')
    assert n<=65535 and n!=127
    key=f.read(4)
    data=f.read(n)
    return op&15,bytes(b^key[i%4] for i,b in enumerate(data))

def upgrade(c, f):
    assert f.readline()==b'GET / HTTP/1.1\r\n'
    headers={}
    for line in f:
        if line==b'\r\n': break
        k,v=line.split(b':',1)
        headers[k.lower()]=v.strip()
    accept=base64.b64encode(hashlib.sha1(headers[b'sec-websocket-key']+b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
    c.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+b'\r\n\r\n')

def session(c, profile):
    c.settimeout(7)
    with c.makefile("rb") as f:
        upgrade(c, f)
        c.sendall(b'\x89\x03abc')
        pong=False
        count=0
        while True:
            op,data=frame(f)
            if op==10:
                assert data==b'abc'
                pong=True
            elif op==9:
                c.sendall(bytes((138,len(data)))+data)
            elif op==2:
                assert data[:64]==b'linux-gaming'.ljust(64,b'\0')
                size=(41,33,25)[profile]
                assert (len(data)-64)%size==0
                records=[data[i:i+size] for i in range(64,len(data),size)]
                assert all(r[0]==0 for r in records)
                off=13 if profile==2 else 1
                kinds=[r[off] for r in records]
                assert kinds[-6:]==([4,5,7,9,11,15] if profile==2 else [4,5,7,8,9,11]),kinds
                keyoff=15 if profile==2 else 21
                assert struct.unpack_from('<HH',records[-6],keyoff)==((17,87,70)[profile],17)
                count+=1
                if count>=3 and pong:
                    (home/'passed').touch()
            elif op==8:
                assert count>=3 and pong
                print(f'profile {profile}: {count} binary frames, pong and close verified')
                return
            else: raise AssertionError(op)

if __name__ == '__main__':
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind(('127.0.0.1',16899))
        server.listen()
        server.settimeout(10)
        (home/'ready').touch()
        if os.environ.get("TIMED_TEST") == "1":
            server.settimeout(23)  # Includes cancellation, re-arming and both dialogs.
            c,_=server.accept()
            assert (home/'armed').exists(), "unexpected connection before timed test"
            delay=time.monotonic()-float((home/'armed').read_text())
            assert 5 <= delay < 7, delay
            start=time.monotonic()
            with c: session(c,0)
            elapsed=time.monotonic()-start
            assert 29 <= elapsed < 31, elapsed
            assert not select.select([server],[],[],2.5)[0], "reconnected after deadline"
            print(f"Timed test connected after {delay:.2f}s, closed after {elapsed:.2f}s, stayed off")
            (home/'finished').touch()
            raise SystemExit
        # First TCP connection fails before upgrade. A fresh dial must succeed.
        c,_=server.accept()
        c.close()
        for profile in range(3):
            c,_=server.accept()
            with c: session(c,profile)
