"""Fixed web-console actions. Never accepts shell commands or key paths."""
import base64
import concurrent.futures
import json
import socket
import sys
import tempfile
from pathlib import Path
from . import crypto, firmware_verify
from .protocol import device_handshake, gateway_handshake


def session(payload, tamper=False):
    pk, sk = crypto.keypair("dsa")
    print("01  Created fresh device KEM keys and a disposable gateway identity.", flush=True)
    a, b = socket.socketpair()
    a.settimeout(5); b.settimeout(5)

    def gateway():
        with b:
            peer = gateway_handshake(b, sk)
            if tamper:
                try:
                    peer.receive()
                except Exception as exc:
                    from cryptography.exceptions import InvalidTag
                    if not isinstance(exc, InvalidTag):
                        raise
                    return "Modified ciphertext rejected. No sensor data accepted."
                raise RuntimeError("Modified ciphertext was accepted")
            received = peer.receive()
            peer.send(b"ack")
            return "Gateway received: " + received.decode("utf-8")

    with concurrent.futures.ThreadPoolExecutor() as pool:
        future = pool.submit(gateway)
        with a:
            device = device_handshake(a, pk)
            print("02  Gateway ML-DSA signature verified. Both peers confirmed their keys.", flush=True)
            print("03  Session: " + device.sid.hex(), flush=True)
            if tamper:
                from .protocol import send
                record = device.encode(payload.encode())
                send(a, 5, device.sid, record[:-1] + bytes([record[-1] ^ 1]))
            else:
                count = device.send(payload.encode())
                if device.receive() != b"ack":
                    raise RuntimeError("Missing authenticated acknowledgement")
                print("04  AES-256-GCM record sent: %d application bytes. Encrypted ACK verified." % count, flush=True)
        print("05  " + future.result(), flush=True)
    print("PASS  Host-to-host secure session. No physical device was contacted.", flush=True)


def firmware(data, tamper=False):
    pk, sk = crypto.keypair("dsa")
    with tempfile.TemporaryDirectory() as folder:
        image = Path(folder) / "candidate.bin"
        image.write_bytes(data)
        manifest, signature = firmware_verify.create(image, "esp32", 2, pk, sk)
        print("01  Candidate: %d bytes; target ESP32; version 2." % len(data), flush=True)
        print("02  SHA-256 digest bound to an ML-DSA-44 signed manifest.", flush=True)
        if tamper:
            image.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            print("03  Changed one byte after signing.", flush=True)
        try:
            firmware_verify.verify(image, manifest, signature, pk, "esp32", 1)
        except ValueError:
            if not tamper:
                raise
            print("PASS  Altered image rejected. Signature and image digest cannot be substituted.", flush=True)
        else:
            if tamper:
                raise RuntimeError("Altered firmware was accepted")
            print("PASS  Signature, target, version and streamed image digest verified.", flush=True)
        print("Application-level verification only. No device was flashed.", flush=True)


def main():
    request = json.load(sys.stdin)
    if request["action"] == "session":
        session(request["payload"], request.get("tamper", False))
    elif request["action"] == "firmware":
        firmware(base64.b64decode(request["data"], validate=True), request.get("tamper", False))
    else:
        raise ValueError("Unknown action")


if __name__ == "__main__":
    main()
