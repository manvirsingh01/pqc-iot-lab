"""Version 1 laboratory protocol: gateway authentication, mutual key confirmation.

Binary integers are network endian. This protocol does not authenticate devices.
Sockets must have timeouts; callers close the connection after any exception.
"""
import hashlib
import hmac
import os
import struct
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from . import crypto

HEADER = struct.Struct("!BB16sI")
MAX_PAYLOAD = 4096
ZERO = bytes(16)
SUITE = b"\x00\x01"  # ML-KEM-512 / ML-DSA-44 / HKDF-SHA256 / AES-256-GCM
DOMAIN = b"PQC-IOT-v1\x00device\x00gateway\x00"

def exact(sock, n):
    result = bytearray()
    while len(result) < n:
        chunk = sock.recv(n-len(result))
        if not chunk:
            raise ValueError("truncated frame")
        result.extend(chunk)
    return bytes(result)

def send(sock, kind, sid, payload):
    if len(payload) > MAX_PAYLOAD or len(sid) != 16:
        raise ValueError("frame bounds")
    sock.sendall(HEADER.pack(1, kind, sid, len(payload)) + payload)
    return HEADER.size + len(payload)

def receive(sock, kind, sid=None):
    version, actual, session, n = HEADER.unpack(exact(sock, HEADER.size))
    if version != 1 or actual != kind or n > MAX_PAYLOAD or (sid is not None and session != sid):
        raise ValueError("invalid frame header")
    return session, exact(sock, n)

def derive(ss, transcript):
    digest = hashlib.sha256(transcript).digest()
    keys = [HKDF(algorithm=hashes.SHA256(), length=32, salt=digest,
                 info=b"pqc-iot-v1/"+label).derive(ss)
            for label in (b"device-to-gateway", b"gateway-to-device", b"confirmation")]
    return digest[:16], digest, keys

def confirmation(key, digest, role):
    return hmac.digest(key, b"pqc-iot-v1/confirm/"+role+digest, "sha256")

class Session:
    def __init__(self, sock, sid, keys, device):
        self.sock, self.sid = sock, sid
        self.tx_direction, self.rx_direction = (0, 1) if device else (1, 0)
        self.tx_key, self.rx_key = keys[self.tx_direction], keys[self.rx_direction]
        self.tx_seq = self.rx_seq = 0

    def encode(self, payload):
        if len(payload) > MAX_PAYLOAD-24 or self.tx_seq >= 2**64-1:
            raise ValueError("record limit")
        seq = struct.pack("!Q", self.tx_seq)
        aad = self.sid + bytes([self.tx_direction, 5]) + seq
        ciphertext = AESGCM(self.tx_key).encrypt(bytes(4)+seq, payload, aad)
        self.tx_seq += 1
        return seq+ciphertext

    def decode(self, record):
        if len(record) < 24 or len(record) > MAX_PAYLOAD:
            raise ValueError("record bounds")
        seq = record[:8]
        if int.from_bytes(seq, "big") != self.rx_seq:
            raise ValueError("replayed or out-of-order record")
        aad = self.sid + bytes([self.rx_direction, 5]) + seq
        payload = AESGCM(self.rx_key).decrypt(bytes(4)+seq, record[8:], aad)
        self.rx_seq += 1
        return payload

    def send(self, payload):
        return send(self.sock, 5, self.sid, self.encode(payload))

    def receive(self):
        return self.decode(receive(self.sock, 5, self.sid)[1])

def device_handshake(sock, trusted_pk):
    pk, sk = crypto.keypair()
    hello = SUITE + os.urandom(32) + pk
    send(sock, 1, ZERO, hello)
    sid, reply = receive(sock, 2)
    if len(reply) != 2+32+768+2420 or reply[:2] != SUITE:
        raise ValueError("invalid gateway reply")
    transcript = DOMAIN + hello + reply[:-2420]
    crypto.verify(reply[-2420:], transcript, trusted_pk)
    ss = crypto.decapsulate(reply[34:802], sk)
    expected_sid, digest, keys = derive(ss, transcript)
    if sid != expected_sid:
        raise ValueError("session binding")
    send(sock, 3, sid, confirmation(keys[2], digest, b"device"))
    proof = receive(sock, 4, sid)[1]
    if not hmac.compare_digest(proof, confirmation(keys[2], digest, b"gateway")):
        raise ValueError("key confirmation failed")
    return Session(sock, sid, keys, True)

def gateway_handshake(sock, signing_sk):
    _, hello = receive(sock, 1, ZERO)
    if len(hello) != 834 or hello[:2] != SUITE:
        raise ValueError("invalid device hello")
    ct, ss = crypto.encapsulate(hello[34:])
    reply = SUITE + os.urandom(32) + ct
    transcript = DOMAIN + hello + reply
    sid, digest, keys = derive(ss, transcript)
    send(sock, 2, sid, reply + crypto.sign(transcript, signing_sk))
    proof = receive(sock, 3, sid)[1]
    if not hmac.compare_digest(proof, confirmation(keys[2], digest, b"device")):
        raise ValueError("key confirmation failed")
    send(sock, 4, sid, confirmation(keys[2], digest, b"gateway"))
    return Session(sock, sid, keys, False)
