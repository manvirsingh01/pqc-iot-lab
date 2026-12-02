import concurrent.futures
import json
import socket
import struct
import tempfile
import unittest
from pathlib import Path
from cryptography.exceptions import InvalidTag
from host import crypto, firmware_verify as fw
from host.protocol import Session, HEADER, MAX_PAYLOAD, receive, device_handshake, gateway_handshake
from scripts.analyse_results import summarise
from scripts.integrate_energy import integrate

class CryptoTests(unittest.TestCase):
    def test_kem_and_implicit_rejection(self):
        pk,sk=crypto.keypair(); ct,ss=crypto.encapsulate(pk)
        self.assertEqual(crypto.decapsulate(ct,sk),ss)
        altered=bytes([ct[0]^1])+ct[1:]
        self.assertNotEqual(crypto.decapsulate(altered,sk),ss)

    def test_signatures(self):
        pk,sk=crypto.keypair("dsa"); sig=crypto.sign(b"message",sk)
        crypto.verify(sig,b"message",pk)
        for bad,message in ((sig,b"changed"),(bytes([sig[0]^1])+sig[1:],b"message")):
            with self.assertRaises(ValueError): crypto.verify(bad,message,pk)

    def test_lengths(self):
        with self.assertRaises(ValueError): crypto.encapsulate(b"short")
        with self.assertRaises(ValueError): crypto.verify(b"short",b"",bytes(1312))

class ProtocolTests(unittest.TestCase):
    def test_session(self):
        pk,sk=crypto.keypair("dsa")
        a,b=socket.socketpair(); a.settimeout(2); b.settimeout(2)
        def serve():
            with b:
                s=gateway_handshake(b,sk)
                self.assertEqual(s.receive(),b"sensor")
                s.send(b"ok")
        with concurrent.futures.ThreadPoolExecutor() as pool:
            job=pool.submit(serve)
            with a:
                s=device_handshake(a,pk); s.send(b"sensor")
                self.assertEqual(s.receive(),b"ok")
            job.result()

    def test_wrong_trust_anchor(self):
        _,sk=crypto.keypair("dsa"); wrong,_=crypto.keypair("dsa")
        a,b=socket.socketpair(); a.settimeout(2); b.settimeout(2)
        def serve():
            with b:
                with self.assertRaises((ValueError,OSError)): gateway_handshake(b,sk)
        with concurrent.futures.ThreadPoolExecutor() as pool:
            job=pool.submit(serve)
            with a:
                with self.assertRaises(ValueError): device_handshake(a,wrong)
            job.result()

    def test_replay_tamper_and_direction(self):
        keys=[bytes([i])*32 for i in (1,2,3)]
        sender=Session(None,bytes(16),keys,True)
        receiver=Session(None,bytes(16),keys,False)
        record=sender.encode(b"data")
        with self.assertRaises(InvalidTag): receiver.decode(record[:-1]+bytes([record[-1]^1]))
        self.assertEqual(receiver.decode(record),b"data")
        with self.assertRaises(ValueError): receiver.decode(record)
        with self.assertRaises(InvalidTag): sender.decode(record)

    def test_oversized_and_truncated_frames(self):
        for frame in (HEADER.pack(1,1,bytes(16),MAX_PAYLOAD+1), HEADER.pack(1,1,bytes(16),4)+b"a"):
            a,b=socket.socketpair()
            with a,b:
                b.sendall(frame); b.shutdown(socket.SHUT_WR)
                with self.assertRaises(ValueError): receive(a,1)

    def test_partial_reads(self):
        class Fragmented:
            def __init__(self): self.data=HEADER.pack(1,1,bytes(16),3)+b"abc"
            def recv(self,n):
                chunk=self.data[:1]; self.data=self.data[1:]; return chunk
        self.assertEqual(receive(Fragmented(),1)[1],b"abc")

class FirmwareTests(unittest.TestCase):
    def test_manifest_policies_and_image(self):
        pk,sk=crypto.keypair("dsa")
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/"image"; image.write_bytes(b"firmware"*20000)
            manifest,sig=fw.create(image,"esp32",5,pk,sk)
            self.assertEqual(fw.verify(image,manifest,sig,pk,"esp32",4),5)
            for target,version in (("esp32-c3",4),("esp32",5),("esp32",6)):
                with self.assertRaises(ValueError): fw.verify(image,manifest,sig,pk,target,version)
            bad=manifest[:-1]+bytes([manifest[-1]^1])
            with self.assertRaises(ValueError): fw.verify(image,bad,sig,pk,"esp32",4)
            image.write_bytes(b"corrupt")
            with self.assertRaises(ValueError): fw.verify(image,manifest,sig,pk,"esp32",4)

class AnalysisTests(unittest.TestCase):
    def test_energy_and_invalid_timestamps(self):
        rows=[dict(time_s=t,voltage_v=3.3,current_a=.1) for t in (0,1,2)]
        self.assertAlmostEqual(integrate(rows)["energy_uj"],660000)
        with self.assertRaises(ValueError): integrate(rows[::-1])
        with self.assertRaises(ValueError): integrate([rows[0]])

    def test_failures_preserved_and_sources_separate(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"run.jsonl"
            rows=[dict(measurement_source=source,algorithm="ML-KEM",parameter_set="512",
                operation="keygen",iteration=i,status=status,elapsed_us=elapsed)
                for source,i,status,elapsed in [("host",0,"PASS",10),("host",1,"FAIL_MEMORY",20),
                    ("host",-1,"FAIL_CORRECTNESS",30),("simulation",0,"PASS",100)]]
            path.write_text("\n".join(map(json.dumps,rows)))
            result=list(summarise([path]))
            self.assertEqual(len(result),2)
            self.assertEqual(result[0]["failures"],1)
            self.assertEqual(result[0]["warmup_failures"],1)
            self.assertEqual(result[0]["configuration_status"],"NOT_MEASURED")

if __name__ == "__main__": unittest.main()
