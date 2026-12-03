# Post-quantum cryptography for IoT

## Project scope

The PQC IoT laboratory evaluates whether constrained devices can establish encrypted sessions and verify firmware with post-quantum cryptography. The implementation uses ML-KEM-512 for shared-secret establishment, ML-DSA-44 for gateway authentication and firmware signatures, and AES-256-GCM for application records. The main embedded target is ESP32. The Python host tools provide a gateway, a reference device, an offline firmware signer, and a browser console.

The project has three execution environments. Host runs exercise the protocol and cryptographic library on the computer. Espressif QEMU executes compiled ESP32 firmware and produces repeatable self-test evidence. Wokwi is configured as an interactive ESP32 simulator. Physical boards are the environment for validating radio behavior, entropy, power, and hardware resource limits.

## Architecture

| Component | Responsibility | Source |
|---|---|---|
| Portable cryptography | Compile the pinned ML-KEM and ML-DSA implementations behind a shared C API | [shared/](../shared/), [dependencies.lock](../dependencies.lock) |
| Host runtime | Load the native library through Python bindings and run the reference protocol, gateway, and device | [crypto.py](../host/crypto.py), [protocol.py](../host/protocol.py), [gateway.py](../host/gateway.py), [device.py](../host/device.py) |
| ESP32 firmware | Run FreeRTOS self-tests, collect measurements, verify firmware images, and optionally connect over Wi-Fi | [firmware/](../firmware/) |
| Firmware signing | Generate signing keys, sign manifests, and verify candidate binaries against target and version policy | [signer.py](../host/signer.py), [firmware_verify.py](../host/firmware_verify.py), [C verifier](../firmware/components/firmware_verify/) |
| Browser console | Submit local experiments, display subprocess output, and inspect or export saved measurements | [web/](../web/), [web_server.py](../host/web_server.py), [web_actions.py](../host/web_actions.py) |
| Measurement pipeline | Run host workloads, capture emulator or physical serial output, summarize runs, and evaluate hardware evidence | [scripts/](../scripts/), [experiments/](../experiments/) |
| Additional platforms | Integrate a common low-RAM self-test harness with Zephyr and Raspberry Pi Pico | [Port guide](PORTS.md) |

The browser talks to a loopback HTTP server. The server launches Python jobs, which call native C for post-quantum primitives. Separately, ESP-IDF compiles the shared C code and ESP32-specific components into firmware. When networking is enabled, the firmware talks directly to the Python gateway over TCP. The gateway can forward decoded telemetry to a local MQTT broker. Emulator serial logs and host benchmark records both feed the results pipeline.

## Secure telemetry exchange

1. The device generates an ephemeral ML-KEM keypair. Its hello carries the suite identifier, a random nonce, and the ephemeral public key.
2. The gateway encapsulates a shared secret to that key. Its reply contains a second nonce, the KEM ciphertext, and an ML-DSA signature over the handshake transcript. The device checks the signature against the provisioned gateway public key.
3. The device decapsulates the shared secret. Both peers use HKDF-SHA256 with the transcript hash to derive directional encryption and confirmation keys. Each peer verifies a role-bound confirmation MAC before exchanging protected records.
4. The device sends a sensor record encrypted and authenticated with AES-256-GCM. The gateway sends an encrypted acknowledgment. Direction-specific keys and increasing sequence numbers bind records to one session and reject replays. An authentication failure leaves the receive counter unchanged.

The application handshake totals 4,208 bytes across four frames, before network transport overhead. Each protected record adds 46 bytes for its frame header, sequence number, and authentication tag. The framing caps payloads at 4,096 bytes. The ESP32 demo sends one synthetic reading per fresh session. The Python peer supports sequential records.

The pinned signature authenticates the gateway. A device label carried into telemetry is application metadata and cannot establish device identity. Production deployment would require a reviewed protocol and a provisioned device identity model. The C firmware wipes its ephemeral workspace on exit. Python immutable byte objects provide no reliable zeroization guarantee. [Protocol contract](README.md#protocol-contract-and-limits)

### Gateway and MQTT

The gateway bounds concurrent connections and rejects excess arrivals. With the optional Paho bridge, accepted telemetry goes into a bounded volatile queue for publication with MQTT QoS 1. The encrypted gateway acknowledgment indicates queue acceptance. Broker delivery has a separate PUBACK recorded by the bridge. Reconnect behavior and delivery against a live broker remain pending validation. A transport-neutral ordered fragment parser is available for future integrations such as BLE or serial. [Device guide progress](DEVICE_GUIDE_PROGRESS.md)

## Firmware verification

The offline signer hashes the candidate image with SHA-256 and signs a binary manifest with ML-DSA-44. The manifest contains a format identifier, target, version, byte length, image digest, and a signer key identifier derived from the public key. The verifier checks the signature against the trusted public key, enforces the target and version policy, streams the image to recompute its digest, and checks its length and hash. A valid signature over the manifest cannot make a modified image pass the digest check.

The ESP32 self-test uses committed public fixtures and tests valid and modified images. The native interoperability harness also checks rollback rejection. In the browser, the host demonstration signs a candidate locally and reports the result of checking it. The current flow ends at a verification decision. OTA transfer and activation, a hardware-protected monotonic version, and power-loss recovery remain open work.

## How the ESP32 simulation works

### Build and boot

ESP-IDF builds a bootloader, partition table, application binary, and ELF. The default profile runs the standalone self-test. The separate network profile enables Wi-Fi and a TCP exchange using the provisioned gateway key. The study profile enables repeated ML-DSA key generation and signing, a low-RAM implementation, and separate counter and heap diagnostics.

From the project root, using an activated ESP-IDF environment:

```sh
idf.py -C firmware build
python scripts/run_qemu.py --qemu build/qemu/qemu/bin/qemu-system-xtensa
```

Use the installed emulator path for the local SDK. The runner reads ESP-IDF flash offsets, merges the artifacts into a 2 MB flash image with esptool, and starts QEMU in headless ESP32 mode. The emulated chip boots the generated image. The runner captures the serial output and parses newline-delimited JSON events. It checks for at least one timed operation, two firmware validation decisions, and passing statuses. It stops after the image decisions, timeout, or emulator exit and reports failed or incomplete runs. Each run retains the merged image, serial log, JSONL records, firmware SHA-256, simulator version, and dependency metadata.

### Work performed in the emulator

At boot, the application reports build and run metadata. A crypto task pinned to core 0 performs warm-up iterations and records measured repetitions. The baseline measures KEM key generation, encapsulation, and decapsulation, followed by valid and modified signature checks. Study mode adds signing-key generation and signature creation, with signature verification outside the signing interval. A rejected modified signature is a passing test. After the crypto loop the firmware checks the valid and modified firmware-image fixtures.

A synthetic one-second sensor timer tracks late periods with 100 ms tolerance. A bounded queue keeps normal serial reporting outside primitive timing brackets. Study-mode instrumentation emits separate records for counter ticks and heap observations. A lifetime minimum free-heap reading covers the run. A study-mode minimum during an operation can include allocations by other tasks. Stack high-water estimates report observed use, while the configured stack is reserved capacity. These distinctions matter when estimating memory requirements.

### Wokwi and Wi-Fi

Open the [firmware folder](../firmware/) in VS Code with the Wokwi extension, build the firmware, then select **Wokwi: Start Simulator**. The board description is in [diagram.json](../firmware/diagram.json). [wokwi.toml](../firmware/wokwi.toml) points to the ESP-IDF flash manifest and ELF under `firmware/build/`. The simulated serial output exposes the firmware self-test events.

To exercise Wi-Fi, build the network profile and point both Wokwi artifact paths at that build. Provision the gateway public key, start the Python gateway, and configure the firmware SSID, host, and port. The provided Wokwi settings use `Wokwi-GUEST` and `host.wokwi.internal`; reaching the Mac uses Wokwi’s private gateway. The ESP32 waits for Wi-Fi connectivity before initiating the gateway-authenticated TCP exchange. The network image has build evidence. A completed Wokwi Wi-Fi session and a physical radio session remain unverified. [Build and network procedure](README.md#esp32-build-and-wokwi)

## Browser console

After installing the host dependencies and fetching the pinned crypto sources if needed, run `make web` and open [the local console](http://127.0.0.1:8080/). The front end polls server state for job results and saved measurements. The server validates inputs, allows one experiment at a time, and captures subprocess output and exit status with a three-minute execution limit.

| Action | What it runs and displays |
|---|---|
| Full demonstration | Authenticates a host session, transfers a sensor reading, verifies a signed image, and confirms that a modified image is rejected |
| Secure session | Sends custom text or sensor JSON between local peers, with a ciphertext modification option to verify integrity rejection |
| Firmware | Verifies a built-in sample or an uploaded binary up to 256 KiB, with an option to modify it after signing |
| Benchmark | Runs 10, 100, or 1,000 repetitions across one or three independent host processes. Each process uses ten warm-ups and measures ten PQC and P-256 operation types |
| Run checks | Runs the Python unit-test suite and displays its output and exit status |
| Measurement results | Lists saved runs, filters by execution environment, shows operation counts, median and p95 latency, and failures, and exports a run summary as CSV |
| Experiment output | Selects recent jobs, displays their captured output and status, and copies the output |

The ESP32 simulation status reflects saved emulator results. Starting a browser job executes host code. Starting QEMU, running Wokwi, and flashing a physical board use their own entry points.

## Results and interpretation

| Evidence | Observed result | What it establishes |
|---|---|---|
| Python tests rerun for this report | 20 passed | Current checked-out host test suite passes |
| Host demonstration | 23°C record exchanged, valid firmware accepted, tampered firmware rejected | Reference session and firmware workflows completed locally |
| Native C interoperability, recorded | ESP32 C protocol worked against the Python gateway using host sockets. Image validity, tampering, and rollback checks passed | C and Python agree on protocol and verifier behavior under the host harness |
| Original ESP32 QEMU run, recorded | 500 measured operations, zero failures, both image checks passed, and zero recorded sensor deadline misses | Compiled ESP32 baseline completed under emulation |
| ESP32 study QEMU run, recorded | 70 measured operations, 70 diagnostic events, two passing image checks | Compiled study build exercised signing and the diagnostic paths in emulation |
| Original QEMU resources, recorded | 30,532 bytes maximum estimated crypto stack use within a 65,536-byte reservation, 226,320 bytes lifetime minimum free heap, 229,120-byte application binary | Resource observations for the standalone baseline configuration |
| Host pilot, recorded | 3,000 samples across three independent processes | Host timing distributions for this pilot |
| Zephyr/Pico common harness, recorded | Host validation passed in endpoint and signing modes | Shared harness logic executes with host timing and entropy |

Historical run IDs, build details, and logs are in [STATUS.md](STATUS.md) and [DEVICE_GUIDE_PROGRESS.md](DEVICE_GUIDE_PROGRESS.md). Raw result directories and build outputs are local artifacts. The report references the recorded evidence for historical runs.

Host timings include Python binding and allocation costs. The P-256 reference uses the host cryptography backend, so it supports host comparisons under that setup. ESP32 emulator timing depends on the emulated clock and workload. The baseline memory figures apply to the standalone build; Wi-Fi, concurrent tasks, and signing can change the resource profile. The linker’s static memory figures exclude dynamic task stacks and heap. Because the workload uses synthetic sensor events, its deadline result covers the test scheduler and workload.

The analysis script groups and summarizes saved operation records while retaining failures and unavailable fields. The physical pipeline captures serial logs and integrates measured voltage and current over event-aligned intervals. The campaign evaluator applies declared budgets and checks evidence completeness, requires three boots by default, and ranks eligible configurations within comparable roles and suites. The saved campaign evaluation has no passing configurations. [Campaign evaluation](../reports/campaign-evaluation.json)

### Physical ESP32 captures, December 2026

Both full-profile captures reported successful valid-image and tamper checks, followed
by a failed gateway session. They share ELF prefix `d8698745`. Each has ten measured
ML-DSA signing attempts. Boot `3e6739d7` had a median of 132,820.5 µs and a p95
and maximum of 247,267 µs. Boot `6dab079f` had a median of 86,548 µs and a p95
and maximum of 350,604 µs. Nearest-rank p95 equals the maximum at this sample size.
The current physical full profile requests at least 100 signing attempts per boot.

The 140 raw CCOUNT readings agree with elapsed microseconds multiplied by 160 MHz
to within 0.07%. Future fixed-frequency ESP32 builds publish core cycles only for
windows within the 32-bit counter range and within 1% of the timer reference.
Core cycles include interrupt and scheduling time. Historical raw records retain
their original null cycle fields. The local classical configuration enables MPI
and SHA acceleration. The signature test receives a precomputed digest. Runtime
use of acceleration by each operation requires separate confirmation.

Physical energy and a successful wireless session are still outstanding.
Application owners must supply the latency, RAM, flash and energy limits before
campaign admission. The independent host vector target, `make test-acvp`, exercises
eight pinned NIST sample cases across ML-KEM-512 and pure ML-DSA-44.

## Reproduction and remaining research work

```sh
source .venv/bin/activate
make demo
make test
make benchmark
python scripts/analyse_results.py results/raw/RUN_ID --output results/processed/summary.csv
```

The [README](README.md) covers initial dependency setup, console startup, ESP-IDF, separate gateway/device execution, and physical serial collection. The [device guide](project_pqc_iot_device_implementation_guide.md) describes platform and measurement procedures.

The current evidence supports host interoperability and ESP32 self-test execution under emulation. Establishing a minimum viable board configuration calls for target SDK builds of the additional ports, physical boot and reliability runs, matched on-device classical measurements, and recorded RAM, flash, and energy budgets. Radio testing should measure the complete handshake and protected records over the selected link. Power traces need instrument calibration and markers around operation boundaries. Battery life requires a measured workload and representative duty cycle. Protocol review and protected OTA activation remain future milestones.
