"""Bounded trusted-gateway MQTT bridge; device labels are not authentication."""
import json
import math
import queue
import re
import threading
import time


def telemetry(payload, experiment, device, session, sequence):
    for label in (experiment, device):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', label):
            raise ValueError('Invalid provisioned topic label')
    if len(payload) > 2048:
        raise ValueError('Telemetry exceeds 2048 bytes')
    data = json.loads(payload)
    if not isinstance(data, dict) or not 1 <= len(data) <= 16:
        raise ValueError('Telemetry must be an object with 1–16 fields')
    for key, value in data.items():
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}', key):
            raise ValueError('Invalid sensor field')
        if key.lower() in {'key','secret','private_key','entropy','shared_secret','password'}:
            raise ValueError('Secret material is not telemetry')
        if type(value) not in (int, float, str, bool) or isinstance(value, str) and len(value) > 256:
            raise ValueError('Sensor values must be bounded scalars')
        if isinstance(value, (float, int)) and not math.isfinite(value):
            raise ValueError('Sensor numbers must be finite')
    return 'pqc-iot/%s/%s/telemetry' % (experiment, device), json.dumps(dict(
        schema_version=2, experiment=experiment, provisioned_device=device,
        device_authenticated=False, session_id=session, sequence=sequence,
        gateway_accepted_at=time.time(), sensor=data), allow_nan=False)


class Bridge:
    """Reject newest on overflow. ACK means queue acceptance, not broker PUBACK.

    Queue is volatile. Shutdown waits up to five seconds, then reports pending
    messages. QoS 1 may redeliver: consumers deduplicate session_id/sequence.
    """
    def __init__(self, host='127.0.0.1', port=1883, capacity=64):
        if host not in ('127.0.0.1','localhost'):
            raise ValueError('This lab bridge only supports a loopback broker')
        if not 1 <= capacity <= 1024:
            raise ValueError('Queue capacity must be 1–1024')
        import paho.mqtt.client as mqtt
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.max_queued_messages_set(capacity)
        self.client.reconnect_delay_set(1, 10)
        self.queue = queue.Queue(capacity)
        self.stop = threading.Event()
        self.client.connect_async(host, port)
        self.client.loop_start()
        self.worker = threading.Thread(target=self._publish, daemon=True)
        self.worker.start()

    def accept(self, *args):
        self.queue.put_nowait(telemetry(*args))

    def _publish(self):
        while not self.stop.is_set():
            try: topic, payload = self.queue.get(timeout=.2)
            except queue.Empty: continue
            try:
                while not self.stop.is_set():
                    if not self.client.is_connected():
                        self.stop.wait(.2); continue
                    info = self.client.publish(topic, payload, qos=1, retain=False)
                    if info.rc != 0:
                        self.stop.wait(.2); continue
                    while not self.stop.is_set() and not info.is_published():
                        self.stop.wait(.1)
                    if info.is_published():
                        record=json.loads(payload)
                        print(json.dumps(dict(event='mqtt_puback',session_id=record['session_id'],
                            sequence=record['sequence'],broker_acked_at=time.time())),flush=True)
                    break
            finally: self.queue.task_done()

    def close(self):
        deadline=time.monotonic()+5
        while self.queue.unfinished_tasks and time.monotonic()<deadline: time.sleep(.1)
        pending=self.queue.unfinished_tasks
        self.stop.set(); self.worker.join(timeout=2)
        self.client.disconnect(); self.client.loop_stop()
        return pending
