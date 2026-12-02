import argparse
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .protocol import gateway_handshake


def serve_connection(conn, addr, sk, bridge, experiment, device_label):
    with conn:
        conn.settimeout(10)
        try:
            session = gateway_handshake(conn, sk)
            for _ in range(3600):
                payload = session.receive()
                if bridge:
                    bridge.accept(payload, experiment, device_label, session.sid.hex(), session.rx_seq - 1)
                print({'peer': addr[0], 'sensor': payload.decode('utf-8')}, flush=True)
                session.send(b'ack')
        except Exception as exc:
            print({'connection_closed': type(exc).__name__}, flush=True)


def main():
    p=argparse.ArgumentParser(description='Bounded PQC laboratory gateway')
    p.add_argument('--key',type=Path,required=True)
    p.add_argument('--bind',default='127.0.0.1')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--max-clients',type=int,default=4)
    p.add_argument('--mqtt',action='store_true')
    p.add_argument('--experiment',default='lab')
    p.add_argument('--device-label',default='unidentified-lab-device')
    a=p.parse_args()
    if not 1<=a.max_clients<=32:p.error('max-clients must be 1–32')
    sk=a.key.read_bytes()
    if len(sk)!=2560:p.error('expected ML-DSA-44 secret key')
    bridge=None
    if a.mqtt:
        from .mqtt_bridge import Bridge,telemetry
        telemetry(b'{"check":true}',a.experiment,a.device_label,'validation',0)
        bridge=Bridge()
    slots=threading.BoundedSemaphore(a.max_clients)
    connections=set();lock=threading.Lock()
    def worker(conn,addr):
        try:serve_connection(conn,addr,sk,bridge,a.experiment,a.device_label)
        finally:
            with lock:connections.discard(conn)
            slots.release()
    try:
        with ThreadPoolExecutor(max_workers=a.max_clients) as pool:
            try:
                with socket.create_server((a.bind,a.port)) as server:
                    print('Gateway listening on %s:%d'%(a.bind,a.port),flush=True)
                    while True:
                        conn,addr=server.accept()
                        if not slots.acquire(blocking=False):
                            conn.close();continue
                        with lock:connections.add(conn)
                        pool.submit(worker,conn,addr)
            finally:
                with lock:
                    for conn in connections:
                        try:conn.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
    except KeyboardInterrupt:pass
    finally:
        if bridge:print({'mqtt_unconfirmed_at_shutdown':bridge.close()},flush=True)

if __name__=='__main__':main()
