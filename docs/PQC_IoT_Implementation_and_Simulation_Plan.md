# PQC IoT: Detailed Implementation and Device Simulation Plan

**Project:** project_pqc_iot  
**Prepared:** 13 November 2026  
**Status:** Implementation roadmap; firmware, experiments, and results remain to be produced.  
**Project folder:** `/Users/manvirsingh/Developer/project`

## 1. Project objective and starting position

The supplied `Untitled document.pdf` asks how small an IoT device can be while reliably using post-quantum cryptography for secure wireless communication and firmware verification. This plan turns that objective into an implementation sequence and a repeatable experiment.

At preparation time, the folder contains the proposal PDF and this plan. No existing firmware, board inventory, dependency lock, simulator configuration, or measurement results were found. Board choices and performance limits below are proposed starting assumptions, to be recorded and frozen before the main experiment.

**Research question:** What is the smallest tested hardware configuration that can run the selected PQC operations, preserve the normal sensor workload, and satisfy explicit latency, memory, energy, and reliability requirements?

The result must be a minimum **among tested configurations**, tied to a particular algorithm, implementation, role, and workload. CPU frequency, architecture, available RAM, and flash do not form one universal ranking.

### Required outputs

| Output | What it must contain |
|---|---|
| Reproducible firmware | Pinned crypto sources, board configuration, build instructions, and firmware hash |
| Functional simulation | Actual compiled cryptographic code executing on a simulated MCU |
| Wireless demonstration | Device establishes keys with a gateway and transmits authenticated encrypted sensor data |
| Firmware verification demonstration | Device verifies a signed manifest and checks the candidate image digest |
| Benchmark dataset | Raw timing, memory, communication, reliability, and measured energy records |
| Comparison report | Classical versus PQC results on the same hardware and workload |
| Minimum configuration result | Passing and failing configurations, requirements, and limits of the conclusion |

## 2. Scope and staged implementation

Implement the project in this order:

1. Make the algorithms work on the development computer.
2. Compile the same portable crypto source for one ESP32 board.
3. Execute self-tests and a sensor workload in Wokwi.
4. Connect the simulated device to a gateway application.
5. Run the equivalent application on a physical board.
6. Measure resource use and energy on hardware.
7. Port the adapter layer to smaller or different boards.
8. Sweep resource budgets and analyse the minimum passing configurations.

Start with **ML-KEM-512** for key establishment and **ML-DSA-44 verification** for signed firmware. Implement ML-DSA key generation and signing as separate benchmarks; the normal firmware update device does not need to hold the publisher's signing key. Expand to ML-KEM-768 and ML-DSA-65 after the first complete experiment works. ML-KEM and ML-DSA are specified in FIPS 203 and FIPS 204 respectively [1, 2].

A bare KEM does not authenticate a peer. The communication experiment must explicitly include authentication or clearly label itself as an unauthenticated primitive benchmark.

## 3. Hardware and software choices

### 3.1 Initial board selection

Use one supported ESP32 development board as the first target. An ordinary ESP32 DevKit is a practical initial choice because ESP-IDF supplies the RTOS, Wi-Fi stack, timers, and memory instrumentation, and Wokwi supports ESP32 execution [5]. Record the exact chip, board revision, flash size, and memory configuration from the actual hardware before publishing specifications.

| Candidate | Role in the experiment | Implementation approach |
|---|---|---|
| ESP32 DevKit | First complete Wi-Fi prototype | ESP-IDF, FreeRTOS, Wokwi, then physical board |
| ESP32-C3 board | Alternative RISC-V device | Separate ESP-IDF target and architecture-specific build |
| ESP32-S3 board | More capable comparison and optional external RAM study | Separate builds with external RAM disabled and enabled, if fitted |
| RP2040 board | Cortex-M0+ compute and memory comparison | Pico SDK adapter; external radio or a wireless board requires separate integration |
| A selected STM32 Cortex-M4 board | Additional embedded comparison | Vendor SDK or supported benchmark framework; select exact part and radio first |

Do not begin with five boards. Complete one board first, then add two materially different configurations. The optional boards are candidates, not hardware already present in this project. Check exact board support in the simulator before investing in a port [7]. A missing simulator model does not prevent physical-board experiments.

### 3.2 Software stack

| Layer | Initial choice | Responsibility |
|---|---|---|
| Device firmware | C with ESP-IDF | Boot, tasks, Wi-Fi, timers, memory, watchdog |
| PQC | Pinned portable C implementations | ML-KEM and ML-DSA |
| Symmetric protection | SDK-supported HKDF and AES-GCM | Derive session keys and protect sensor records |
| Classical comparison | SDK-supported ECDH P-256 and ECDSA P-256 | Practical existing-device baseline |
| Gateway | Small host application using the same crypto adapter | Protocol peer, logging, update delivery |
| Experiment controller | Python | Serial collection, run orchestration, parsing, analysis |
| Simulation | Wokwi for VS Code | Execute the compiled MCU firmware |
| Results | JSON Lines plus derived CSV | Preserve raw structured evidence and produce tables |

Prefer a small command-line gateway first. A dashboard can be added once the data pipeline is trustworthy.

### 3.3 Crypto implementation selection

Evaluate `pq-code-package/mlkem-native` and `pq-code-package/mldsa-native` as portable C sources [3, 4]. Begin with their portable backends. MCU compatibility and memory fit must be demonstrated by compilation and execution; a portable implementation is not a guarantee that every parameter set fits every board.

For each imported dependency:

1. Select an explicit release or commit and record it in `dependencies.lock`.
2. Preserve the license and source provenance.
3. Follow the selected revision's integration example and configuration headers.
4. Build only the required parameter sets and operations.
5. Implement the required randomness callback through the platform adapter.
6. Run the implementation's known-answer tests and cross-check with an independent implementation or official vectors where available.
7. Record compiler version, optimization, implementation backend, and all memory-reduction settings.

The current mldsa-native documentation describes a RAM-reduction option [4]. Treat this as a separate measured configuration because reducing memory can increase runtime. Do not substitute old Kyber or Dilithium submission code and label it standardized ML-KEM or ML-DSA without verifying conformance.

## 4. System architecture and device operation

```mermaid
flowchart TD
    A[Experiment controller] --> B[Gateway application]
    A --> C[Serial result collector]
    B <-->|Wi-Fi protocol| D[IoT firmware]
    D --> E[Sensor task]
    D --> F[Crypto adapter]
    D --> G[Measurement adapter]
    G --> C
    H[Offline update signer] -->|Signed manifest and image| B
    I[Power measurement instrument] --> C
```

The computer cross-compiles C into machine code for the selected MCU. The firmware image is loaded into the simulator or flashed into the board. The MCU then executes the crypto locally. The gateway is a separate peer and must not secretly perform the device's measured operation.

On ESP32, ESP-IDF provides FreeRTOS. Use a sensor task, a crypto/protocol task, and a low-priority result output task. Pass bounded messages through a queue. Do not put expensive cryptographic work inside an interrupt handler. On a bare-metal port, the same logical work can run through a main loop and timer interrupts; an operating system is not required by the algorithms themselves.

### Firmware modules

| Module | Responsibilities | Completion evidence |
|---|---|---|
| `platform` | Time, optional cycle counter, RNG, GPIO, allocation, transport | Board diagnostics and adapter checks |
| `crypto_adapter` | Stable project API around selected implementations | Known-answer and round-trip checks |
| `benchmark` | Operation selection, repetitions, timing boundaries | Structured records with unique run IDs |
| `sensor` | Periodic sample generation and missed-deadline counters | Sampling continues during crypto work |
| `protocol` | Framing, authentication, key derivation, replay handling | Successful exchange and rejection cases |
| `firmware_verify` | Manifest parsing, signature verification, image hashing | Valid candidate accepted; modified candidate rejected |
| `telemetry` | Buffered record output and build metadata | Parser accepts complete records |

## 5. Proposed project layout

Create the following paths as the implementation proceeds. These are planned files; this document does not imply that they already exist.

| Path | Purpose |
|---|---|
| `README.md` | Setup, supported boards, and demonstration steps |
| `dependencies.lock` | Exact toolchain and crypto revisions |
| `firmware/CMakeLists.txt` | ESP-IDF project definition |
| `firmware/main/` | Application state machine and benchmark entry point |
| `firmware/components/crypto_adapter/` | Project crypto API and imported implementation wrappers |
| `firmware/components/platform/` | Device services and measurement helpers |
| `firmware/components/protocol/` | Bounded message parser and session state |
| `firmware/components/firmware_verify/` | Signed manifest verification |
| `firmware/sdkconfig.defaults` | Shared, documented baseline settings |
| `firmware/boards/` | Target-specific configuration defaults |
| `firmware/wokwi.toml` | Paths to compiled firmware and ELF |
| `firmware/diagram.json` | Simulated board and optional peripherals |
| `host/gateway/` | Gateway implementation |
| `host/signer/` | Offline update signing utility |
| `scripts/collect_serial.py` | Serial record collection |
| `scripts/run_matrix.py` | Experiment orchestration |
| `scripts/analyse_results.py` | Summaries and plots |
| `experiments/` | Run profiles, requirements, and fault scenarios |
| `tests/` | Vectors, interoperability, parser, and protocol checks |
| `results/raw/` | Immutable logs, traces, manifests, and power samples |
| `results/processed/` | Derived CSV and statistical summaries |
| `reports/` | Figures, interpretation, and final report |

Keep secret keys and local credentials outside committed source. Use dedicated disposable fixtures for reproducible tests.

## 6. Setup and first build instructions

### 6.1 Prepare the Mac development environment

1. Install the official ESP-IDF toolchain using Espressif's current macOS installation instructions [11]. Choose a supported release and record its exact version.
2. Install VS Code and its Wokwi extension for simulation.
3. Prepare a Python virtual environment for the future collector and analysis scripts.
4. Record the host OS, toolchain versions, and selected board.
5. Confirm that a stock ESP-IDF example builds before adding PQC.

Example commands after ESP-IDF installation and after the planned source files have been created:

```bash
cd /Users/manvirsingh/Developer/project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install pyserial pandas matplotlib
cd firmware
idf.py set-target esp32
idf.py menuconfig
idf.py build
idf.py size
```

These commands describe the intended workflow. They cannot build this project until the firmware source tree exists. Use the actual IDF environment activation path from the installation guide. Pin Python package versions after establishing a working environment.

### 6.2 First firmware milestone

Start with an application that prints a build identifier, target name, CPU frequency, reset reason, free heap, and task stack configuration. Add a one-second heartbeat and simulated sensor values. Then add one crypto operation at a time:

1. ML-KEM key generation.
2. Encapsulation with the generated public key.
3. Decapsulation and shared-secret equality check within the local test harness.
4. ML-DSA verification of a fixed valid fixture.
5. Rejection of a modified message and modified signature.
6. Full ML-DSA key generation and signing benchmarks if the memory budget permits.

Do not print shared secrets or private keys in result logs. Public artifact digests and boolean correctness results are sufficient.

### 6.3 Firmware configuration controls

Define project-owned configuration options for algorithm, parameter set, operation, repetition count, workload mode, task stack size, external RAM use, transport, and measurement source. Record these values with every run.

Use fresh build directories or a clean reconfiguration when changing chips. An ESP32 binary cannot be used as an ESP32-C3 binary.

## 7. Secure communication experiment

### 7.1 Implement primitives before designing the session

Measure ML-KEM key generation, encapsulation, and decapsulation independently. Then integrate them into a laboratory session protocol. Keep primitive timing separate from handshake time, which also includes authentication, hashing, serialization, transport, and key confirmation.

For the first authenticated session, provision a trusted gateway ML-DSA public key into the device through the lab setup process. Give the device an ephemeral ML-KEM key pair for each session. The gateway encapsulates to this key and signs the transcript. The device verifies that signature before accepting the session. This authenticates the gateway; device authentication requires an additional provisioned credential and a separate protocol extension.

### 7.2 Message sequence

1. **Device hello:** send protocol version, offered algorithms, device nonce, and ephemeral ML-KEM public key.
2. **Gateway reply:** send selected algorithms, gateway nonce, KEM ciphertext, and a signature over a canonical transcript containing both roles, both nonces, the offered and selected algorithms, public key, and ciphertext.
3. **Device validation:** enforce length and algorithm bounds, verify the signature with the pinned gateway key, then decapsulate.
4. **Key derivation:** use a documented HKDF construction with transcript binding and separate labels for device-to-gateway, gateway-to-device, and confirmation keys.
5. **Key confirmation:** exchange and verify transcript-bound confirmation MACs before releasing application data.
6. **Protected records:** use AES-GCM with a per-direction key and unique nonce for each record; authenticate the session identifier, direction, sequence number, and message type as associated data.
7. **Session cleanup:** erase ephemeral keys and shared secrets when the session ends or fails. Reboot starts a new handshake so counters cannot restart under an old key.

This is a research protocol requiring review, not a claim of production-grade TLS interoperability. Keep its protocol version and byte encoding frozen for comparisons. A future production direction can use a maintained protocol library with supported PQC integration.

### 7.3 Transport and packet sizes

Start with TCP to simplify complete-message delivery. Define a fixed-size header containing protocol version, message type, session identifier, and bounded payload length. TCP is a byte stream: receive loops must handle partial reads and combined messages.

Set explicit maximum lengths before allocating memory. Send keys and signatures in binary; using JSON/base64 changes wire size. For a later UDP experiment, add fragment identifiers, bounded reassembly, expiry, duplicate handling, and retransmission policy. Count the extra traffic.

Capture the actual encoded handshake. Report separately:

- Cryptographic object bytes.
- Application framing bytes.
- Transport/network traffic visible at the capture point.
- Retransmissions and retries.
- Radio airtime only when supported by an appropriate physical measurement.

A gateway packet capture does not necessarily include every Wi-Fi MAC retransmission.

## 8. Firmware verification experiment

Use the host as the firmware publisher and the IoT device as the verifier.

1. Build a candidate firmware image and calculate its cryptographic digest.
2. Create a canonical manifest with format version, target board, firmware version, image length, digest algorithm, image digest, and signer key identifier.
3. Sign the canonical manifest using the selected ML-DSA API and its documented message/context handling.
4. Provision the trusted publisher public key into the device through the lab setup.
5. Deliver the manifest, signature, and candidate image.
6. Validate manifest bounds, target compatibility, and version policy.
7. Verify the manifest signature and stream the image through the selected hash implementation.
8. Compare the calculated digest with the signed digest and report acceptance or rejection.

Signing a manifest that contains an image digest is a signed-manifest design. Do not call this HashML-DSA unless that standardized API is actually implemented.

Begin with an **application-level verification demonstration** that records a decision without activating the candidate. A later OTA milestone must handle partition capacity, complete writes, interrupted updates, boot selection, rollback, and a protected trust anchor. Merely calling ML-DSA from the application does not modify the chip ROM's secure-boot algorithm or establish an end-to-end secure boot chain.

Measure signature verification and image hashing separately, then measure the full update-validation path. Stream large images so the device does not need an image-sized RAM buffer.

## 9. Wokwi simulation instructions

### 9.1 What simulation establishes

Wokwi executes compiled firmware for supported MCUs. Use it to check startup, algorithm correctness, memory allocation paths, task coordination, parsers, virtual peripherals, and gateway exchanges [5-8].

Wokwi can cap the simulated CPU execution rate and its simulation clock may differ from wall-clock progress [5, 6]. Therefore, simulator timing and cycle outputs must be labelled as simulated. Physical timing, energy, radio behavior, and hardware reliability require physical measurements. Setting `cpuFrequency` to `max` does not turn the simulator into a calibrated hardware benchmark.

### 9.2 Local simulation setup

1. Create and build the ESP-IDF firmware using the correct target.
2. Open the `firmware` folder in VS Code.
3. Generate a `diagram.json` with the supported board matching the build target, using Wokwi's board examples.
4. Add a heartbeat LED or virtual sensor only after console output works.
5. Configure `wokwi.toml` using the actual build artifact paths.
6. Start Wokwi through the extension and inspect boot output.
7. Run self-tests before enabling networking.

Example configuration for a future ESP-IDF project named `pqc_iot`:

```toml
[wokwi]
version = 1
firmware = "build/flasher_args.json"
elf = "build/pqc_iot.elf"
```

Confirm the generated filenames and the extension's accepted ESP-IDF format against its project configuration documentation [8]. Keep the configuration beside `diagram.json`. Wokwi uses a built image; rebuilding is required after firmware changes.

### 9.3 Simulation scenarios

| Scenario | Procedure | Evidence to collect |
|---|---|---|
| Boot | Start simulator and read diagnostics | Build hash, target, configuration |
| KEM | Run local key generation, encapsulation, decapsulation | Matching secret result and operation status |
| Signature | Verify valid and modified fixtures | Valid accepted, modified rejected |
| Sensor coexistence | Run periodic sampling during crypto | Queue size, sampling gaps, dropped samples |
| Allocation failure | Inject controlled allocation failures | Bounded error and recoverable state |
| Protocol errors | Send oversized, truncated, replayed, or invalid records | Explicit rejection without crash |
| Gateway interruption | Stop and restart the gateway | Timeout, cleanup, fresh session |
| Update validation | Deliver valid and altered manifests/images | Correct acceptance decisions |

### 9.4 Connect the simulator to the gateway

Start the gateway on a known host port. Configure the simulated ESP32 networking as described in Wokwi's Wi-Fi guide [6]. A gateway on the development computer requires a supported route, such as Wokwi's private gateway, with availability depending on the installed setup. `localhost` inside firmware is not the Mac's loopback address.

First prove basic TCP connectivity with a small bounded message. Then enable the crypto handshake. If the local gateway route is unavailable, use a controlled reachable test endpoint or complete the single-device self-test stage first. Record transport mode in the experiment manifest.

For development, deterministic test vectors are useful. They must have a separate build setting from live entropy. A simulation RNG is not evidence of physical entropy quality.

## 10. Move from simulation to a physical device

1. Confirm the exact board, USB interface, flash size, target architecture, and power requirements.
2. Rebuild for that target with hardware entropy and physical-network settings.
3. Keep Wi-Fi credentials in a local configuration excluded from source control.
4. Identify the serial device using the operating system's device list.
5. Flash and monitor using the actual serial port.
6. Repeat functional checks and confirm the gateway receives protected samples.
7. Compare simulation and physical behavior before beginning measurements.

Example after the firmware exists:

```bash
cd /Users/manvirsingh/Developer/project/firmware
idf.py -p /dev/cu.REPLACE_WITH_ACTUAL_PORT flash monitor
```

Record the firmware hash for both environments. If configuration changes produce different binaries, record both hashes and the differences; do not describe them as identical binaries.

For power measurement, define the measurement boundary explicitly: complete development board or MCU supply rail. A development board measurement can include regulator, USB bridge, and LEDs. Route power through the instrument according to the board's electrical documentation and avoid a second USB path bypassing the current measurement. Use a GPIO marker to align cryptographic operations with the trace.

## 11. Benchmark design and measurements

### 11.1 Experiment modes

| Mode | Purpose | Conditions |
|---|---|---|
| Primitive | Algorithm cost | No network transfer inside the timed interval |
| Concurrent workload | Application interference | Sensor task and normal scheduling active |
| Session | Practical communication | Authentication, KEM, KDF, confirmation, transport |
| Firmware validation | Practical update cost | Manifest verification plus image hashing |
| Endurance | Reliability | Repeated operations and controlled interruptions |

For each operation, begin with 10 warm-up iterations and 100 measured iterations for development. For final eligible configurations, target at least 1,000 measured operations over at least three independent boots. Increase the run count when variability or rare failures warrant it. Long signature operations may require a documented smaller pilot before the final campaign.

Use varied inputs. Keep known-answer vector correctness checks separate from timing runs. Preserve failed attempts and timeouts rather than removing them from the dataset.

### 11.2 Execution time

On ESP32 use `esp_timer_get_time()` for elapsed microseconds [9, 10]. Allocate required buffers and prepare inputs outside the timed primitive interval unless the experiment explicitly measures allocation too. Buffer results and print after the timed interval.

Illustrative pseudocode:

```c
prepare_inputs_and_buffers();
measurement_marker_high();
int64_t start_us = platform_time_us();
int status = crypto_operation();
int64_t end_us = platform_time_us();
measurement_marker_low();
record_result_after_measurement(status, end_us - start_us);
```

Report the timing bracket and instrumentation overhead. A measurement with task preemption represents elapsed service time; it is not pure CPU execution time. Keep interrupts and watchdog behavior realistic for application measurements.

### 11.3 Cycle counts

Use a documented hardware cycle counter when available. Espressif documents `cpu_hal_get_cycle_count()` and notes that counts are per core [9]. Pin the measuring task to one core, fix or record clock behavior, and handle counter wraparound. A 32-bit counter can wrap during a long operation, so simple subtraction is safe only when the interval is known to be shorter than one full counter period.

A Cortex-M4 port may use DWT CYCCNT if the selected MCU and debug configuration support it. A Cortex-M0+ port must not assume that DWT CYCCNT exists; use its documented timer or an external measurement instead. Do not present `elapsed_time × nominal_frequency` as directly measured cycles. Label it as an estimate when used.

### 11.4 RAM

Collect static sections from the linker map, allocated task stacks, dynamic heap use, crypto scratch space, and network buffers. Prevent double counting: task stacks and scratch buffers may already be represented in heap allocations.

For ESP-IDF, record free heap, largest free block, and minimum free heap [12]. Lifetime minima are not automatically the peak caused by one operation; use an operation-local measurement method, allocator tracing, or a reset between controlled runs. Record task stack high-water marks and verify the units for the selected SDK.

Distinguish these results:

- Total RAM requirement for the firmware configuration.
- Additional memory attributable to the crypto operation.
- Minimum remaining free memory during the application workload.
- Largest available contiguous block and allocation failures.

A before/after heap difference can miss temporary allocations. A reserved stack size is a capacity allocation, while a high-water mark estimates observed usage; report both.

### 11.5 Flash

Use `idf.py size`, the linker map, and actual firmware image length. Compare a baseline application against a build with PQC enabled under the same settings. Record total firmware size and the incremental increase. Include OTA partitions and two-image capacity when evaluating update feasibility.

### 11.6 Energy

Use a physical current/power instrument with sufficient sampling bandwidth for the operation duration. Record instrument model, sample rate, supply voltage, calibration assumptions, measurement boundary, and any dropped samples.

For samples indexed by i:

`Energy_J ≈ sum(Voltage_i × Current_i × interval_i)`

`Average_power_W = Energy_J / elapsed_seconds`

Report total active energy and, optionally, incremental energy relative to a matched idle trace. Keep those definitions distinct. For short operations, measure a batch with known repetition count and account for the harness overhead. CPU-only and radio-session measurements need separate records. Simulator-based energy estimates must remain explicitly modelled estimates with assumptions.

### 11.7 Communication and reliability

Measure serialized handshake bytes, protected record overhead, retries, completed sessions, failed sessions, reconnect time, and sensor deadline misses. Report median, p95, minimum, maximum, and sample count for latency; include confidence intervals where useful.

`Success_rate = successful_attempts / total_attempts`

Zero failures in 1,000 trials does not prove zero failure probability. Under suitable independent-trial assumptions, the rough rule of three gives a 95% upper failure-rate bound of about `3 / 1000 = 0.3%`. State the assumptions and do not treat repeated operations on one boot as fully independent hardware trials.

## 12. Define passing requirements before collecting final data

The following are provisional project targets, not expected measured results. Confirm or revise them before freezing the experiment profile.

| Requirement | Proposed initial gate |
|---|---|
| Cryptographic correctness | All selected vectors and interoperability cases pass |
| Rejection behavior | Altered signatures, invalid framing, and replayed records rejected |
| Valid operations | No failures in the defined final-run sample; report statistical limits |
| Sensor workload | 1 sample/second, no missed deadlines in the defined normal-load run |
| Session establishment | p95 at most 2 seconds on the controlled local network |
| Update validation | p95 at most 5 seconds for a documented fixed image size |
| Memory | No allocation failures or stack overflow; retain a declared safety reserve |
| Watchdog | No resets or undisclosed watchdog disabling |
| Energy | Record measured values; set the pass limit from a stated battery/use-case budget |

Choose the update image size, run duration, RAM reserve, and battery budget before final testing. If a target is changed after viewing results, retain the old profile and label the new experiment. Report primitive feasibility separately from meeting the full application gate.

## 13. Find the minimum workable configuration

1. Establish a passing hardware baseline with external RAM disabled unless it is part of the declared device configuration.
2. Sweep permitted CPU frequencies while keeping other settings fixed.
3. Sweep crypto arena and task-stack capacities using explicit configuration limits.
4. Rebuild with only required parameter sets and operations.
5. Evaluate streaming, buffer reuse, and supported low-memory implementation options individually.
6. Run the full workload and reliability profile on candidate boundary configurations.
7. Repeat on smaller physical devices or different architectures.
8. Retain the nearest failing configuration and its classified failure reason.

An artificial heap limit tests a software memory budget. It does not reproduce all characteristics of a physically smaller MCU. Static allocations, RTOS memory, network buffers, and memory-bank restrictions still matter. Report artificial limits and physical device results separately.

Classify each attempted configuration as `PASS`, `FAIL_MEMORY`, `FAIL_DEADLINE`, `FAIL_CORRECTNESS`, `FAIL_RELIABILITY`, `UNSUPPORTED`, or `NOT_MEASURED`. A supported port that runs out of RAM is a useful negative result. A missing port is not proof that the chip cannot run PQC.

Report separate minima for KEM use, firmware verification, device signing, and the combined application. A device that verifies an update may be unable to generate signatures under the same resource budget.

## 14. Fair classical comparison

Use the same board, clock policy, compiler optimization, sensor workload, transport, and repetition methodology. Record SDK hardware acceleration and backend choices. Keep a practical accelerated baseline if that is the device's normal behavior; optionally add a software-only comparison as a separate series.

Compare ECDH P-256 with ML-KEM as key-establishment workflows, explaining that the operations and security properties differ. Compare ECDSA P-256 verification with ML-DSA verification for the same manifest format and image. Classical algorithms provide a current-device reference and do not offer post-quantum protection.

Report absolute measurements and ratios. Avoid claiming that different parameter sets or security models are exactly equivalent.

## 15. Result format and provenance

Each run needs a manifest containing:

- Run ID, timestamp, source commit or source archive hash, firmware hash, and experiment profile.
- Board/chip identification, CPU frequency, flash, internal RAM, external RAM, and power supply.
- Compiler, SDK, crypto revision, parameter set, backend, optimization, and RTOS settings.
- Measurement source: `host`, `simulation`, or `hardware`.
- RNG mode, workload, transport, repetition count, and instrument details.

Each operation record should contain these fields:

| Field | Meaning |
|---|---|
| `run_id`, `boot_id`, `iteration` | Link the sample to its experiment and boot |
| `algorithm`, `parameter_set`, `operation` | Exact work performed |
| `status`, `error_code` | Outcome, including failures |
| `elapsed_us`, `cycles` | Elapsed time and cycles where actually available |
| `heap_min_free_bytes`, `stack_observed_bytes` | Clearly defined memory observations |
| `tx_bytes`, `rx_bytes` | Bytes counted at a declared layer |
| `energy_uj`, `energy_source` | Measured or modelled energy with provenance |
| `sensor_deadline_misses`, `reset_reason` | Application impact and failure clues |

Use `null` for unavailable measurements rather than zero. Keep immutable raw logs and generate summaries from scripts. Associate external power traces with run IDs and GPIO event markers. Never overwrite raw failures with later successful retries.

## 16. Implementation milestones and schedule

This is an indicative ten-week sequence; progress depends on board availability and porting effort.

| Phase | Timing | Work | Exit condition |
|---|---|---|---|
| Requirements | Week 1 | Freeze initial board, operations, profiles, and sources | Experiment specification and dependency manifest |
| Host crypto | Week 2 | Integrate portable sources and verify vectors | Correct host operations and fixtures |
| Device firmware | Week 3 | Platform adapter, tasks, primitives, structured logging | ESP32 builds and produces valid records |
| Wokwi | Week 4 | Board configuration, workload, fault scenarios | Repeatable functional simulation |
| Gateway session | Week 5 | Framing, transcript authentication, key confirmation, AEAD | Protected sensor exchange and rejection cases |
| Firmware validation | Week 6 | Publisher tool, manifest, streaming hash, verification | Valid and tampered update demonstrations |
| Physical measurements | Week 7 | Serial, timing, memory, GPIO and power traces | Reproducible hardware baseline |
| Additional devices | Week 8 | Adapter ports and resource sweeps | Passing/failing configurations documented |
| Full campaign | Week 9 | Classical comparisons, repetition, endurance | Complete raw dataset and summaries |
| Report and demo | Week 10 | Charts, limitations, conclusions, reproduction guide | Minimum-configuration result supported by evidence |

## 17. Ordered implementation checklist

### Milestone A: First reproducible prototype

- [ ] Create the planned firmware and host folders.
- [ ] Pin toolchain and crypto revisions.
- [ ] Build and run a stock ESP-IDF example.
- [ ] Add platform time, RNG, memory, and log adapters.
- [ ] Integrate ML-KEM-512 and ML-DSA-44 verification.
- [ ] Check known-answer vectors and valid/invalid fixtures.
- [ ] Add periodic sensor workload and bounded result buffering.
- [ ] Add Wokwi board configuration and run the actual firmware.

### Milestone B: Application demonstrations

- [ ] Implement length-bounded transport framing.
- [ ] Implement the authenticated gateway session and key confirmation.
- [ ] Add AEAD sequence numbers, nonce rules, and replay rejection.
- [ ] Add offline manifest signing and device validation.
- [ ] Repeat with corrupted data, disconnects, allocation failures, and restarts.

### Milestone C: Evidence and final analysis

- [ ] Flash a physical board and record its configuration.
- [ ] Verify timing brackets and measurement overhead.
- [ ] Collect RAM, flash, wire-size, and physical energy evidence.
- [ ] Add the classical comparison under matched conditions.
- [ ] Run boundary configurations and keep failures.
- [ ] Port to additional devices and identify minimum passing configurations.
- [ ] Produce tables, plots, limitations, and reproduction instructions.

## 18. Likely problems and responses

| Problem | Likely cause | Action |
|---|---|---|
| Stack overflow | Large automatic arrays or insufficient task stack | Inspect stack/map evidence; use documented scratch allocation and appropriate stack sizing |
| Allocation failure with free RAM remaining | Fragmentation or contiguous-block requirement | Record largest free block; use bounded preallocation where suitable |
| Host works, MCU fails | Architecture assumptions, alignment, source configuration, or RNG adapter | Isolate the failing operation and compare fixtures and API contracts |
| Signing latency varies | Rejection sampling and scheduling | Record distribution and timeouts; avoid assuming a hard bound from an average |
| Simulation is slow | Host load or simulator execution limits | Reduce development repetitions and keep physical results separate |
| Gateway unreachable | Incorrect network route, address, or firewall | Prove basic TCP connectivity before debugging crypto |
| Apparent RAM savings are inconsistent | Different baselines or missed transient allocations | Use the same build/workload and explicit measurement boundaries |
| Energy readings miss short operations | Instrument bandwidth or marker alignment | Batch operations and validate trace resolution |
| Update verifies but boot fails | Target mismatch or incomplete OTA integration | Keep verification and boot activation as distinct milestones |
| Small board cannot complete a role | Genuine resource constraint or unfinished port | Classify the reason and retain the evidence |

## 19. Final report and demonstration structure

The report should include the research question, hardware inventory, implementation versions, protocol roles, measurement methods, requirements, raw-data provenance, results, failure cases, and limits.

Create these result views:

1. Timing distributions by device, algorithm, operation, and workload.
2. Total and incremental RAM/flash requirements.
3. Physical energy per operation and per completed session.
4. Application and captured network bytes per handshake.
5. Sensor deadline impact during crypto operations.
6. Feasibility table showing the nearest passing and failing configurations.

The demonstration should show a device booting, verifying its crypto fixtures, establishing an authenticated gateway session, transmitting protected samples, accepting a valid signed firmware manifest, and rejecting an altered image. End with the saved measurements and the evidence for the minimum tested configuration.

If hardware is unavailable, deliver the functional simulation and portability results with hardware timing, energy, and physical reliability explicitly marked as pending. Do not fill those columns with invented measurements.

## 20. Official references and implementation documentation

References were consulted while preparing this plan on 13 November 2026. Pin exact dependency revisions during implementation because live documentation and default branches can change.

1. NIST, FIPS 203, ML-KEM: https://csrc.nist.gov/pubs/fips/203/final
2. NIST, FIPS 204, ML-DSA: https://csrc.nist.gov/pubs/fips/204/final
3. PQ Code Package, mlkem-native integration and configuration: https://github.com/pq-code-package/mlkem-native/blob/main/README.md
4. PQ Code Package, mldsa-native integration and memory options: https://github.com/pq-code-package/mldsa-native/blob/main/README.md
5. Wokwi, ESP32 simulation and CPU frequency behavior: https://docs.wokwi.com/guides/esp32
6. Wokwi, ESP32 Wi-Fi networking and gateway behavior: https://docs.wokwi.com/guides/esp32-wifi
7. Wokwi, supported hardware: https://docs.wokwi.com/getting-started/supported-hardware
8. Wokwi, project configuration: https://docs.wokwi.com/vscode/project-config
9. Espressif, performance measurement and cycle counters: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/performance/speed.html
10. Espressif, ESP Timer: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/esp_timer.html
11. Espressif, ESP-IDF getting started: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/index.html
12. Espressif, heap allocation and measurement: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/mem_alloc.html

**Immediate next task:** implement the initial ESP-IDF firmware, portable crypto adapter, host fixtures, and Wokwi configuration described in Milestone A.
