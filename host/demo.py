import concurrent.futures
import socket
import tempfile
from pathlib import Path
from . import crypto, firmware_verify
from .protocol import device_handshake, gateway_handshake

def main():
    pk, sk = crypto.keypair("dsa")
    a, b = socket.socketpair()
    a.settimeout(5); b.settimeout(5)
    def gateway():
        with b:
            session = gateway_handshake(b, sk)
            value = session.receive()
            session.send(b"ack")
            return value
    with concurrent.futures.ThreadPoolExecutor() as pool:
        task = pool.submit(gateway)
        with a:
            session = device_handshake(a, pk)
            session.send(b'{"temperature_c":23}')
            assert session.receive() == b"ack"
        print("Authenticated host session:", task.result().decode())
    with tempfile.TemporaryDirectory() as d:
        image = Path(d)/"image.bin"; image.write_bytes(b"laboratory candidate image"*100)
        manifest, sig = firmware_verify.create(image, "esp32", 2, pk, sk)
        firmware_verify.verify(image, manifest, sig, pk, "esp32", 1)
        print("Valid firmware accepted")
        image.write_bytes(b"tampered image")
        try: firmware_verify.verify(image, manifest, sig, pk, "esp32", 1)
        except ValueError: print("Tampered firmware rejected")
        else: raise AssertionError("tamper accepted")

if __name__ == "__main__": main()
