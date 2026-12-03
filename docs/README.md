# PQC IoT laboratory

Implementation of `Untitled document.pdf` and `PQC_IoT_Implementation_and_Simulation_Plan.md`.
The project investigates ML-KEM-512 key establishment and ML-DSA-44 firmware
verification on constrained devices, with an ESP32 first target.

## Start here

### Browser console

Run `make web`, then open **http://127.0.0.1:8080**. The black-and-white console
runs the real host demo, sends custom encrypted messages, checks uploaded firmware
candidates (up to 256 KiB), runs benchmarks, and exports measurement summaries.
Tamper controls test rejection. Actions run locally; this page does not flash or
connect to physical boards. Stop the server with Ctrl+C.


```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/fetch_dependencies.py --check
make
make test
make demo
```

The existing `third_party` checkouts are pinned in `dependencies.lock`. On a fresh
copy without dependencies, run `python scripts/fetch_dependencies.py` first.
The host build needs a C99 compiler and make. macOS and Linux use `/dev/urandom`.
No mock PQC or Python substitutes for ML-KEM/ML-DSA are used: both host and MCU
compile the same upstream portable C sources through `shared/crypto_adapter.c`.

This workspace also contains a disposable laboratory gateway keypair in
`.secrets/gateway/` and its provisioned public header. The `keygen` command below
is for new installations; existing files are intentionally not overwritten.

`make demo` runs two host peers over a local socket, confirms their session keys,
exchanges an AES-GCM protected sensor record, then accepts a signed firmware
candidate and rejects an altered image. This is a host demonstration, not MCU simulation.

## What is implemented

| Area | Implementation |
|---|---|
| Crypto | Pinned ML-KEM-512 and ML-DSA-44 C libraries; OS/ESP entropy adapters |
| Validation | Upstream deterministic vectors, round trips, signature corruption, framing, replay and rollback tests |
| Communication | Binary TCP framing, pinned gateway signature, transcript-bound HKDF, bidirectional confirmation, AES-256-GCM |
| Firmware verification | Fixed binary signed manifest, target/version policy, streaming SHA-256; host and ESP32 verifiers |
| ESP32 | RTOS sensor timer, bounded logging queue, primitive benchmarks, signature/image rejection fixtures, optional Wi-Fi client |
| Wokwi | Board diagram and configuration referencing compiled ESP-IDF artifacts |
| Experiments | Independent host-process runs, JSONL/provenance, classical P-256 reference, CSV summaries, serial collection and instrument-trace integration |

See [docs/STATUS.md](STATUS.md) for validation evidence and remaining
physical experiments. No minimum viable hardware result is claimed yet.

## Separate gateway and host device

Generate separate gateway and publisher keys. Secret files are created with mode
0600 and exclusive creation; existing keys are never silently overwritten.

```sh
python -m host.signer keygen .secrets/gateway
python -m host.signer keygen .secrets/publisher
python -m host.gateway --key .secrets/gateway/secret.key
```

In another terminal with the same Python environment:

```sh
python -m host.device --trusted-key .secrets/gateway/public.key --samples 5
```

The gateway defaults to loopback. For a board on a controlled lab LAN, select an
appropriate listening address with `--bind`, and set the device's gateway address.
The gateway processes one connection at a time and uses ten-second socket timeouts.
The firmware sends one synthetic reading per session and verifies the encrypted ACK.
Reconnects require a fresh handshake and fresh ephemeral KEM keys.

## Sign a firmware candidate

```sh
python -m host.signer sign firmware/build/pqc_iot.bin .secrets/publisher --target esp32 --version 2
```

This creates `.manifest` and `.sig` siblings. The verifier is
`host.firmware_verify.verify(image, manifest_bytes, signature_bytes, trusted_public_key,
target, current_version)` and the MCU equivalent is `pqc_firmware_verify()`.
The MCU callback streams data in at most 1 KiB chunks. Integrate it with the storage
or download source when implementing OTA. Verification does not activate an image,
alter ROM secure boot, or persist a protected rollback counter. The caller supplies
the trusted current version; it must be stored securely in a deployment.

## ESP32 build and Wokwi

Use ESP-IDF v5.5.1. A local SDK/tool installation lives under `.toolchains/` in this
workspace; these large build tools are excluded from source control.

```sh
export IDF_TOOLS_PATH="$PWD/.toolchains/espressif"
. .toolchains/esp-idf/export.sh
cd firmware
idf.py set-target esp32
idf.py build
idf.py size
```

On another computer, install the same SDK version using
[Espressif's installation guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32/get-started/index.html).
Activate that installation instead of the workspace-local path above.

Open `firmware/` in VS Code with the Wokwi extension, build, then run **Wokwi:
Start Simulator**. `wokwi.toml` uses `build/flasher_args.json` and
`build/pqc_iot.elf` per the [Wokwi ESP-IDF configuration](https://docs.wokwi.com/vscode/project-config).
The simulation label defaults to enabled. It must be disabled in `idf.py menuconfig`
for physical board measurements. Simulator timings do not establish physical speed or energy.

Firmware startup runs KEM key generation/encapsulation/decapsulation, valid and
modified signature checks, and valid/modified firmware-image verification. Public
fixtures are committed in `firmware/main/fixture.h`; regenerate only deliberately
with `python scripts/generate_fixture.py` from the project root. No fixture signing
secret is retained. Changing fixtures changes the firmware hash.

For a simulated or physical Wi-Fi demonstration:

```sh
# From project root, after gateway key generation:
python scripts/provision_gateway.py .secrets/gateway/public.key
# Then from firmware/, in an activated IDF environment:
idf.py menuconfig
idf.py build
```

Under **PQC IoT experiment**, enable networking and set SSID, password, gateway host
and port. `Wokwi-GUEST` and `host.wokwi.internal` are lab defaults; accessing the Mac
requires Wokwi's private gateway. Start the Python gateway with a suitable bind
address. `localhost` on the device does not refer to the Mac. Credentials stay in
the ignored local `sdkconfig`. The public trust-anchor header is also ignored.

A separate Wi-Fi-enabled image has already been built under `firmware/build-network/`.
To reproduce that configuration from the project root with IDF activated:

```sh
idf.py -C firmware -B firmware/build-network -D SDKCONFIG=build-network/sdkconfig -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.network' reconfigure build
```

To simulate this separate image in Wokwi, change both artifact paths in
`firmware/wokwi.toml` from `build/` to `build-network/`. The default paths retain the
standalone self-test build that was executed in QEMU.

For a physical board, select the actual serial port:

```sh
idf.py -p /dev/cu.YOUR_BOARD flash
# In a separate Python environment with pyserial installed, from project root:
python scripts/collect_serial.py /dev/cu.YOUR_BOARD results/raw/board-run
```

Do not run the collector and IDF monitor on the same serial port simultaneously.
Standalone self-tests enable the ESP32 internal entropy source. It is disabled
before Wi-Fi starts; Wi-Fi supplies live entropy for network operations. Do not
enable ADC use concurrently with the internal entropy source. Simulation entropy
is not evidence of hardware entropy quality.

## Benchmarks and results

The compiled ESP32 self-test image has also been executed in Espressif QEMU.
To reproduce, activate ESP-IDF, install `qemu-xtensa` with `idf_tools.py` (on macOS
the runtime also needs Homebrew `libgcrypt`, `sdl2`, `libslirp`, `glib`, `gettext`),
then run from the project root:

```sh
python scripts/run_qemu.py --qemu build/qemu/qemu/bin/qemu-system-xtensa
```

The path above is available in this workspace. On a fresh installation pass the
actual `qemu-system-xtensa` path from your SDK tools. The runner saves the flash
image, raw serial output, JSONL records and firmware hash in a unique run folder.
It checks the self-test firmware; Wi-Fi is validated separately, not by this QEMU run.

To test the actual C wire protocol and streaming verifier on the host, activate
ESP-IDF to expose CMake, then run:

```sh
cmake -S tests/native -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native -j 4
python scripts/check_c_interop.py
```

This links the firmware C sources with mbedTLS and POSIX sockets and checks them
against the Python gateway. It is an interoperability check, not MCU execution.

```sh
make benchmark
# Use the run directory printed by that command:
python scripts/analyse_results.py results/raw/RUN_ID --output results/processed/summary.csv
```

The pilot uses ten warm-ups and 100 measured iterations over three independent host
processes. It preserves failures, records dependency revisions and binary hashes,
and uses `null` for unavailable RAM, cycles, energy and sensor measurements. It
does not convert host observations into hardware claims. Host times include
Python binding/allocation overhead. Classical measurements use cryptography's
OpenSSL backend; they are a host reference, not a matched MCU comparison.

ESP32 heap readings are lifetime minima, not per-operation transient peaks. Stack
observations are high-water usage estimates, distinct from reserved stack capacity.
The sensor timer has a one-second period and counts late periods with 100 ms
tolerance. It produces a synthetic workload rather than reading a physical sensor.
Output occurs outside primitive timing brackets through a bounded queue.

For physical energy, crop a trace to GPIO/event markers and supply CSV columns
`time_s,voltage_v,current_a`, then run:

```sh
python scripts/integrate_energy.py trace.csv --run-id RUN_ID --instrument METER_MODEL --boundary 'complete development board'
```

The integration uses trapezoidal power integration and requires increasing finite
timestamps. Record instrument calibration, sampling rate, dropped samples, and the
measurement boundary separately. This code does not fabricate physical traces.

## Protocol contract and limits

All multibyte integers are network endian. Frame header: version u8, type u8,
session ID 16 bytes, payload length u32. Payload limit: 4096 bytes. Types: hello=1,
reply=2, device confirmation=3, gateway confirmation=4, protected record=5.
Suite `0x0001` fixes ML-KEM-512/ML-DSA-44/HKDF-SHA256/AES-256-GCM.

Hello is suite + 32-byte nonce + 800-byte public key. Reply is suite + 32-byte nonce
+ 768-byte ciphertext + 2420-byte signature. The transcript is
`PQC-IOT-v1\0device\0gateway\0 || hello || reply_without_signature`.
Pure ML-DSA uses context `pqc-iot-v1`. HKDF salt is SHA-256(transcript); the labels
are specified in `host/protocol.py`. The session ID is its first 16 bytes.
Confirmation MACs bind the digest and sender role. Records use separate directional
keys, nonce `zero_u32 || sequence_u64`, and AAD `session_id || direction_u8 || type_u8
|| sequence_u64`. Strict sequence checks reject replay; failed authentication does
not advance the receive counter. The C demo accepts only ACK sequence zero in a
fresh session; the Python peer supports sequential records.

The application handshake is 4208 bytes including four 22-byte frame headers,
excluding TCP/IP/Wi-Fi overhead. A protected payload adds 46 application bytes
(22 header + 8 sequence + 16 authentication tag). Capture traffic to measure actual
network and radio overhead.

The protocol authenticates the gateway only. It is a research protocol, not a
reviewed production TLS replacement. C ephemeral workspace is wiped on exit.
Python immutable bytes cannot promise secret zeroization; use the host tools only
as a laboratory peer/offline publisher under the stated threat model.

## Sources and licenses

The original proposal and plan are retained unchanged. Cryptographic sources are
from [mlkem-native](https://github.com/pq-code-package/mlkem-native) and
[mldsa-native](https://github.com/pq-code-package/mldsa-native); their licenses and
copyright notices remain in their checkouts. `dependencies.lock` records exact
commits. Vector checks use upstream fixtures and do not claim independent NIST
certification. Additional board ports, final hardware campaigns, physical energy,
and a defensible minimum configuration remain research work requiring equipment.

The [benchmark methodology](BENCHMARK_METHODOLOGY.md) describes stage sequencing, frozen plans, GPIO joins, and campaign admission.
