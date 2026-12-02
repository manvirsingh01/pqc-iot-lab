# Device guide implementation and validation progress

Updated 14 November 2026. This report supersedes the earlier appended progress notes. Historical ESP32 results in STATUS.md remain unchanged.

## Implemented

- Optional loopback Paho MQTT bridge, bounded telemetry/queue, QoS 1, reconnect logic and PUBACK timestamps. Encrypted gateway ACK means queue acceptance, not broker delivery. Queue is volatile; labels do not authenticate devices.
- Bounded concurrent gateway workers, excess-connection rejection and shutdown logic.
- Zephyr and Pico source integrations using pinned portable C and low-RAM ML-DSA. Both default to an unclassified environment; explicit hardware/simulation labeling is required. Pico requires a reviewed external RNG provider.
- Common harness records KEM keygen/encapsulation/decapsulation, valid/tampered signature verification, optional ML-DSA keygen/signing, and an overall completion result. Signing is enabled with PQC_BENCH_SIGNING=ON and requires additional memory. It is not yet a repeated on-device benchmark.
- Transport-neutral bounded ordered fragment parser; no BLE/serial radio driver implied.
- Campaign evaluator and compatible manifest. Missing counters or budgets do not pass. Invalid numeric evidence is rejected, three boots are required by default, and Pareto ranking separates declared roles/profiles/suites.
- Version-2 environment compatibility and mean latency in result summaries.

## Validation performed locally

| Check | Result | Evidence |
|---|---|---|
| Python tests | 20 passed | device-guide-tests.log |
| Actual shared C harness, low-RAM endpoint mode | Host compilation/execution passed; 5 operations and final completion | port-host-validation.jsonl |
| Actual shared C harness, low-RAM signing mode | Host compilation/execution passed; 7 operations and final completion | port-host-validation.jsonl |
| Campaign template evaluation | Runs successfully; no configurations pass | campaign-evaluation.json |

The C harness check uses the host OS RNG and process CPU clock. It does not validate MCU timing, target SDK integration, physical memory or hardware entropy.

## Reproduction

From the project root:

```sh
.venv/bin/python -m unittest discover -s tests -v
python3 scripts/check_port_selftest.py
python3 scripts/evaluate_campaign.py experiments/hardware/campaign.json
```

For the optional MQTT bridge after installing its dependency and Mosquitto:

```sh
python -m pip install -r requirements-mqtt.txt
mosquitto -c experiments/mosquitto-lab.conf -v
# Separate terminal:
python -m host.gateway --key .secrets/gateway/secret.key --mqtt --experiment trial --device-label lab-board --max-clients 4
```

## Open gates

Zephyr tooling, Pico SDK configuration and Mosquitto are not available in this environment. SDK builds, on-device signing, live MQTT delivery/reconnect, gateway saturation/shutdown stress, physical radio/power campaigns, independent ACVP vectors, cycle/operation-local heap instrumentation, isolated C3 and Teensy ports, matched MCU classical benchmarks, expanded parameter sets and protected OTA remain unfinished. Hardware-rooted rollback requires a selected boot chain and physical power-loss/recovery validation. No minimum hardware or battery-life conclusion is claimed.

See the root project_pqc_iot_Device_Implementation_Guide.md for exact routes, commands, acceptance gates and measurement limitations.

## ESP32 study implementation (14 November)

New `firmware/sdkconfig.study` enables repeated on-MCU ML-DSA keygen/signing,
low-RAM ML-DSA, and separate counter/heap diagnostics. Signing outputs are verified
outside the measured interval. Crypto work is pinned to core 0; counter values
are rejected as invalid for intervals of ten seconds or longer. Counter diagnostics
are not yet calibrated physical CPU-cycle measurements. Heap diagnostics capture
the minimum free 8-bit heap during the operation window, including other tasks;
they are not attributed crypto allocations. Original baseline config remains unchanged.

Build with an activated ESP-IDF environment:
```
python scripts/build_esp_target.py esp32 --study
python scripts/run_qemu.py --qemu build/qemu/qemu/bin/qemu-system-xtensa --build-dir build/port-esp32-study
```
The isolated build helper also accepts C3/S3/C6 compile candidates. This does not
validate their entropy setup, radio, board flash settings or target-bound update
fixtures. SDK-specific target toolchains must be installed separately.

Validation: isolated study firmware compiled and executed in Espressif QEMU.
Saved run `results/raw/qemu-368ba1a50d0745dca4b385ba97e35ebe/` contains 70 measured
operations (10 repetitions × 7 operations), 70 separate instrumentation events,
and two passing firmware-image checks. All measured operations passed. An initial
runner display counted instrumentation events as operations; the counter and
summary parser now distinguish these. These remain simulation observations.
