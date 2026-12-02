"""Exercise actual firmware C protocol against Python gateway on loopback TCP."""
import concurrent.futures
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from host import crypto
from host.protocol import gateway_handshake

def main():
    binary=ROOT/"build/native/pqc_interop"
    subprocess.run([str(binary)],check=True)
    pk,sk=crypto.keypair("dsa")
    with tempfile.TemporaryDirectory() as d:
        key=Path(d)/"public.key"; key.write_bytes(pk)
        with socket.create_server(("127.0.0.1",0)) as listener:
            listener.settimeout(5)
            def server():
                conn,_=listener.accept()
                with conn:
                    conn.settimeout(5)
                    session=gateway_handshake(conn,sk)
                    data=session.receive()
                    assert b"temperature_c" in data
                    session.send(b"ack")
            with concurrent.futures.ThreadPoolExecutor() as pool:
                job=pool.submit(server)
                subprocess.run([str(binary),"127.0.0.1",str(listener.getsockname()[1]),str(key)],check=True,timeout=10)
                job.result()
    print("Firmware C client / Python gateway TCP interoperability passed")

if __name__ == "__main__": main()
