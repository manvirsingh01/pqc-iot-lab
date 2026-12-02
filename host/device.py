import argparse
import json
import socket
import time
from pathlib import Path
from .protocol import device_handshake

def main():
    p = argparse.ArgumentParser(description="Host device peer (not MCU simulation)")
    p.add_argument("--trusted-key", type=Path, required=True)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--samples", type=int, default=5)
    a = p.parse_args()
    with socket.create_connection((a.host, a.port), timeout=10) as sock:
        session = device_handshake(sock, a.trusted_key.read_bytes())
        for i in range(a.samples):
            session.send(json.dumps({"sample": i, "temperature_c": 22+i%4}).encode())
            print(session.receive().decode())
            time.sleep(1)

if __name__ == "__main__": main()
