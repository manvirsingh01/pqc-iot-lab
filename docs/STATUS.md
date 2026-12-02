# Implementation and validation status

Both supplied documents were read and retained unchanged. The initial ESP32
prototype and host experiment tooling are implemented. This is a validated
prototype, not the completed multi-device hardware study described in the plan.

## Current device-guide extension status

The original ESP32 evidence below is historical. Additional source integrations and local fixes are described in [DEVICE_GUIDE_PROGRESS.md](DEVICE_GUIDE_PROGRESS.md). The latest local run passed 20 Python tests and compiled/executed the shared low-RAM C harness on the host with signing disabled and enabled. The original ESP32 firmware remains unchanged; host harness execution does not validate Zephyr/Pico SDK builds or physical signing. MQTT and multi-client gateway sources exist, but live integration validation remains pending. See the progress report for saved logs and unresolved gates.

## Evidence collected (original ESP32 baseline)

| Check | Outcome |
|---|---|
| Host portable C build | Passed with Apple clang 21.0.0, `-O2` |
| Upstream ML-KEM-512 deterministic and randomized vector examples | Passed |
| Upstream ML-DSA-44 deterministic and randomized vector examples | Passed |
| Python project tests | 11 passed |
| Host authenticated session / encrypted sensor exchange | Passed |
| Host signed manifest / altered image rejection | Passed |
| Actual firmware C client against Python gateway over TCP | Passed |
| Actual firmware C streaming image verifier | Valid image, tampered image and rollback checks passed |
| ESP32 self-test build | Passed, ESP-IDF v5.5.1 / Xtensa GCC 14.2.0 |
| ESP32 Wi-Fi-enabled build | Passed; HKDF enabled by the network configuration |
| Compiled ESP32 self-test image in Espressif QEMU | 500 recorded operations, zero failures |
| QEMU firmware manifest/image checks | Valid candidate accepted; modified candidate rejected |
| QEMU sensor timer | Zero recorded missed deadlines during this run |
| Host pilot | 3 independent processes × 100 repetitions × 10 operations = 3,000 samples |

Reproduction commands are in the root README. Vector fixtures come from the
selected upstream implementations; independent standardized vector coverage and
formal security review are still separate tasks.

## Saved runs

- Latest host pilot: `results/raw/c30362960c684390a6b791f80ed17fc7/`.
- Initial host pilot (retained): `results/raw/86f184f7b91248c9ac7ae4b926d0b7f5/`.
- ESP32 simulation: `results/raw/qemu-820ce22f8931496d9b9b9dfd64fdfd17/`.
- Derived tables: `results/processed/host-pilot.csv` and `results/processed/esp32-qemu.csv`.
- Self-test build log: `build/firmware-build.log`; size report: `build/firmware-size.log`.
- C interoperability binary: `build/native/pqc_interop`.
- Wi-Fi image: `firmware/build-network/pqc_iot.bin`; build log: `build/firmware-network-build.log`.
- Exact image sizes and SHA-256 hashes: `reports/build-artifacts.json`.

Raw manifests record the dependency metadata available at execution time; later
updates to the project lock file do not rewrite historical manifests. The QEMU
serial build event independently records the actual SDK version and ELF hash.

## Observed simulation resource values

The self-test firmware uses a 65,536-byte crypto task stack and a 160 MHz configured
CPU. The QEMU run observed a maximum stack usage estimate of 30,532 bytes and a
lifetime minimum free heap of 226,320 bytes. Neither is an operation-local peak
allocation measurement. These figures apply to the standalone self-test image,
without the active Wi-Fi workload.

The self-test `.bin` length is 229,120 bytes. The linker size report shows 16,888
bytes of static DRAM and 50,083 bytes of IRAM. Dynamic task stacks and heaps are
additional; static DRAM is not the total application RAM requirement. These are
build/simulation observations, not physical device measurements.

## What remains to establish the research conclusion

1. Run the configured Wokwi workflow and Wi-Fi exchange, or flash the physical
   ESP32 and execute the same exchange. QEMU execution does not validate Wokwi or
   the physical Wi-Fi radio.
2. Record the actual board inventory, clock policy, power supply, radio settings,
   and firmware hashes. Freeze RAM reserve, image size and battery energy limits.
3. Instrument physical power with aligned operation markers. Collect transient
   allocation, stack, baseline/incremental flash and network capture evidence.
4. Add matched on-device ECDH/ECDSA benchmarks. Existing P-256 results are host-only.
5. Run at least three physical boots and the final reliability campaign, including
   disconnects, allocation pressure, watchdog resets and interrupted transfers.
6. Port to additional selected boards and execute resource-boundary sweeps. Retain
   failing configurations. Only then report a minimum among tested configurations.

ML-KEM-768/ML-DSA-65, on-device signing benchmarks, OTA image activation and protected
rollback storage are not implemented in this initial parameter-set prototype.
The gateway protocol authenticates the gateway, not the device. The firmware
network demonstration sends one protected synthetic reading per fresh session.
No physical energy, battery-life or minimum-hardware result has been invented.
