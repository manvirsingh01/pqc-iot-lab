# project_pqc_iot: small-device implementation and benchmarking guide

Prepared 14 November 2026. Source verification date: 14 November 2026. Project directory: `/Users/manvirsingh/Developer/project`.

## Contents

1. [Purpose and existing evidence](#1-purpose-evidence-and-scope)
2. [Algorithms and byte sizes](#2-standardized-algorithms-and-exact-byte-sizes)
3. [Hardware catalogue](#3-hardware-catalogue-and-feasibility-categories)
4. [Common porting contract](#4-common-porting-contract)
5. [Builds and device integration](#5-builds-and-device-specific-integration)
6. [Minimal validation workflow](#6-minimal-ml-kemml-dsa-validation-workflow)
7. [MQTT and gateway topology](#7-gateway-mqtt-and-transport-topology)
8. [Firmware verification](#8-firmware-verification-and-safe-activation)
9. [Measurement protocol](#9-measurement-protocol)
10. [Simulation options](#10-simulation-emulation-and-host-execution)
11. [Phased rollout](#11-phased-rollout-with-explicit-acceptance-gates)
12. [Repository additions and checklist](#12-suggested-repository-additions-and-handover-checklist)
13. [Source maintenance](#13-source-use-and-maintenance)

## 1. Purpose, evidence and scope

Determine the smallest **tested** IoT configuration that can reliably perform standardized ML-KEM key establishment and ML-DSA authentication/firmware verification while meeting declared workload, memory, latency and energy limits. A smaller board outline is not necessarily a smaller computational configuration.

This guide uses the supplied `Untitled document.pdf` (successfully extracted and read), `PQC_IoT_Implementation_and_Simulation_Plan.md`, current source code, `README.md`, `dependencies.lock`, and `docs/STATUS.md`. The referenced ChatGPT conversation contained the original request but no additional attachments or implementation answer. The PDF requires execution time, peak memory, energy, communication overhead, reliability, minimum tested resources, and matched classical comparisons. Those requirements drive the workflow below.

The earlier plan's statement that no implementation exists is historical. Current project files take precedence for implementation status. No hardware was flashed and no physical performance measurement was made. Zephyr/Pico source integrations now exist, but have not been built with their target SDKs. The shared port harness has been compiled and executed on the host in endpoint and signing-enabled modes. Commands for existing functionality are separated from templates for future ports. Public specifications establish capacity and software support, not PQC performance.

### Existing project versus proposed work

| Area | Existing evidence/code | Still required |
|---|---|---|
| Algorithms | Portable C ML-KEM-512 and ML-DSA-44 through `shared/crypto_adapter.c` | Additional parameter sets and alternative backends |
| Host | Build, vectors, tests, gateway/device demo, benchmark scripts | Independent standardized vectors; matched MCU classical implementation |
| ESP32 | ESP-IDF self-test and Wi-Fi builds; firmware verification; saved QEMU run | Physical execution, radio and energy evidence |
| MCU operations | KEM keygen/encapsulation/decapsulation; valid/invalid ML-DSA verification | Physical signing measurements; original ESP32 signing instrumentation |
| Transport | Authenticated TCP/AES-GCM; optional loopback MQTT bridge; bounded multi-client workers | Live broker validation; BLE/serial/Thread drivers |
| Firmware | Signed manifest and streaming image verification | Protected rollback state, bootloader enforcement, OTA staging/activation |
| Measurements | Elapsed microseconds, lifetime minimum free heap, task stack estimate | Hardware cycles, operation-local memory peaks, physical energy |

`docs/STATUS.md` reports 500 QEMU operations without failures, a 65,536-byte crypto task stack, 30,532-byte maximum observed stack-use estimate, and 226,320-byte lifetime minimum free heap for the standalone image. It reports a 229,120-byte application binary, 16,888-byte static DRAM and 50,083-byte IRAM. **These are prior build/simulation observations, not physical measurements or universal requirements.** Wi-Fi, signing, different compilers and other architectures can change them. See `reports/build-artifacts.json` and the original raw runs for provenance.

### Current local validation and unresolved gates

The supplied progress notes have been reconciled against files, rather than appended as contradictory status fragments. Current evidence:

| Component | Evidence available now | Remaining gate |
|---|---|---|
| Python project/guide tests | 20 tests pass; `reports/device-guide-tests.log` | Live broker, worker saturation and physical networking tests |
| Common low-RAM port harness | Host compiler/execution passes endpoint (5 operations) and signing-enabled (7 operations), with final completion checks; `reports/port-host-validation.jsonl` | Zephyr/Pico SDK compilation and on-device validation |
| Environment labels | CMake default `unclassified`; explicit hardware/simulation/host selection | Verify actual environment against run provenance |
| Campaign evaluator | Missing counters/budgets cannot pass; negative/nonfinite measurements rejected; minimum boots enforced; different roles/profiles/suites not compared in Pareto ranking | Populate real measured evidence and application budgets |
| Campaign template | Runs through evaluator without schema error; no configuration passes; `reports/campaign-evaluation.json` | Exact hardware inventory and complete measurements |
| Fragment reassembly | Ordered bounded parser exists; basic reassembly/conflict test passes | Driver integration, broader expiry/fault tests and radio evidence |
| MQTT/concurrency | Source implementations exist; schema tests pass | Live broker/reconnect/shutdown and concurrency stress validation |
| Independent ACVP / protected OTA | Not implemented | Pinned independent vectors; selected board boot chain and protected state; power-loss tests |

Reproduce the local checks:

```sh
.venv/bin/python -m unittest discover -s tests -v
python3 scripts/check_port_selftest.py
python3 scripts/evaluate_campaign.py experiments/hardware/campaign.json
```

`check_port_selftest.py` compiles the actual common C harness against the pinned libraries and OS RNG. Its timer is the host process CPU clock, not MCU wall time. It validates control flow and both compile modes, not target SDK compatibility, stack safety or device performance. Final `port_selftest_complete` must pass; primitive return-code records alone cannot establish successful key agreement or generated-signature verification.

The evaluator expects `limits` and `configurations`, now included in the campaign template. Each measured configuration requires explicit correctness, attempts, failures, resets, physical_boots and finite nonnegative latency/RAM/flash/energy values. It defaults to at least 100 attempts and 3 boots. Limits remain null until requirements are set. Its PASS means those numeric gates passed; it does not independently authenticate evidence or prove trusted boot. Missing role/profile/suite metadata must be completed before scientific comparison.

Zephyr (`west`), Pico SDK configuration and Mosquitto are unavailable in the current environment. Target SDK builds, physical energy/radio data, on-device signing measurements, cycle/heap instrumentation, additional parameter sets, Teensy/isolated C3 ports, and hardware-rooted OTA therefore remain open. They are explicit acceptance gates, not resolved by changing a Markdown checkbox. The original ESP32 artifacts and historical evidence remain unchanged.

### Recommended first campaign

Start with an original ESP32 to reproduce the existing work, XIAO ESP32C3 for a compact RISC-V Wi-Fi device, nRF52840 DK for Cortex-M4/BLE, Pico 2 W for Cortex-M33/Wi-Fi, and NUCLEO-L432KC for a constrained 64 KiB boundary. Add NUCLEO-F411RE as an M4 comparison target and Teensy 4.1 as a high-resource reference. These are engineering recommendations, not measured feasibility results. Do not purchase every board in the catalogue: choose one representative per architecture/resource tier, then add nearby failing configurations.

## 2. Standardized algorithms and exact byte sizes

Use FIPS 203 ML-KEM and FIPS 204 ML-DSA. Historical Kyber/Dilithium implementations and their vectors are not automatically interchangeable with the final standards. Check NIST publication notices/errata when freezing a campaign. Passing vectors does not confer FIPS module validation. [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final), [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final).

| Algorithm | Public key bytes | Expanded secret key bytes | Ciphertext/signature bytes | Shared secret bytes |
|---|---:|---:|---:|---:|
| ML-KEM-512 | 800 | 1,632 | 768 ciphertext | 32 |
| ML-KEM-768 | 1,184 | 2,400 | 1,088 ciphertext | 32 |
| ML-KEM-1024 | 1,568 | 3,168 | 1,568 ciphertext | 32 |
| ML-DSA-44 | 1,312 | 2,560 | 2,420 signature | — |
| ML-DSA-65 | 1,952 | 4,032 | 3,309 signature | — |
| ML-DSA-87 | 2,592 | 4,896 | 4,627 signature | — |

ML-DSA sizes are also tabulated in [RFC 9881](https://www.rfc-editor.org/info/rfc9881/). These are serialized object sizes, **not working-RAM requirements**. Compact private seeds, if supported by an API, require expansion and do not eliminate operation scratch memory. The current adapter fixes the first row of each family and uses pure ML-DSA with context `pqc-iot-v1`.

Start with two roles: **endpoint** = KEM keygen/decapsulation plus signature verification; **full benchmark** = all KEM and ML-DSA operations including keygen/sign. The gateway encapsulates and signs; the offline publisher signs firmware. Test each role separately. Signing can be more demanding and has variable latency from rejection sampling. Never infer signing feasibility from verification success.

Current pinned sources:

- `mlkem-native`: `efad37719b1dd43af185070b9ec69a5c8005c7e0`.
- `mldsa-native`: `e3682dd65f65ef3172c9ee576f2298ddceb25e6c`.
- ESP-IDF: `v5.5.1`, commit `fcae32885b0296b32044cb99ecbdc50d98dddb83`.

Retain these for baseline reproduction. Live documentation may describe newer releases; do not silently upgrade the baseline. The upstream projects provide portable implementations; the local `mldsa-native/examples/basic_lowram/README.md` documents `MLD_CONFIG_REDUCE_RAM`. Evaluate that as a separate configuration, measuring its speed tradeoff. Test-only random generators must never seed deployed keys. [mlkem-native](https://github.com/pq-code-package/mlkem-native), [mldsa-native](https://github.com/pq-code-package/mldsa-native).

For optimized Cortex-M4 comparisons, inspect the pinned algorithm directories and platform support in [pqm4](https://github.com/mupq/pqm4). Confirm that the selected implementation is final ML-KEM/ML-DSA and passes the same fixtures. pqm4 is benchmarking software, not a physical device or an OS. Do not copy its results into this project's hardware results.

## 3. Hardware catalogue and feasibility categories

All catalogue entries below are physical MCU/board families. Development kits may be physically large while containing a constrained MCU. Simulators are listed separately in section 10.

**P** = strong candidate for endpoint and full primitive experiments, pending port and measurement. **C** = constrained candidate; start serial-only and endpoint-only, reduce memory and then add networking. **B** = boundary research/negative control; the current application is not a plausible unchanged fit. None of these letters means hardware-tested PASS. Wireless stack availability and coexistence are separate from silicon radio capability.

Memory values describe nominal silicon or explicitly identified target memory, not free heap. KB/MB retain manufacturers' capacity notation; KiB/MiB are binary units where the source uses them. Flash can be internal, module/package flash, or board-mounted external flash. EEPROM/ROM is not general-purpose application RAM. Specify module suffix and board revision before ordering or building.

### 3.1 Xtensa and Espressif RISC-V

| Physical board / MCU | Main architecture | Internal SRAM | Flash / external RAM | Transport | Rating and implementation route |
|---|---|---:|---|---|---|
| ESP32-DevKitC / ESP32-WROOM variant | Xtensa LX6; selected modules dual-core | 520 KB | Module-dependent; inventory exact suffix; no assumed PSRAM | Wi-Fi, BT/BLE; UART | P; existing `esp32` ESP-IDF path |
| ESP32-WROVER-based development board | Xtensa LX6 | 520 KB | Flash and PSRAM depend on WROVER module | Wi-Fi, BT/BLE | P; compare internal-only versus PSRAM explicitly |
| ESP32-S2-Saola / ESP32-S2 | Xtensa LX7, single-core | 320 KB | Module-dependent flash/PSRAM | Wi-Fi; USB/UART; no BLE | P; ESP-IDF `esp32s2`, change USB/GPIO configuration |
| ESP32-S3-DevKitC / ESP32-S3 | Xtensa LX7, dual-core | 512 KB | Module-dependent flash/PSRAM | Wi-Fi, BLE, USB/UART | P; ESP-IDF `esp32s3`; disable PSRAM for first comparison |
| XIAO ESP32S3 / ESP32-S3R8 | Xtensa LX7, dual-core | 512 KB | 8 MB flash + 8 MB PSRAM | Wi-Fi, BLE, USB | P; `esp32s3`; use XIAO pinout and memory configuration |
| ESP32-C3-DevKitM / ESP32-C3 | RV32 single-core | 400 KB | Verify module flash variant | Wi-Fi, BLE; USB serial/JTAG or UART | P; ESP-IDF `esp32c3`; replace Xtensa-only instrumentation |
| XIAO ESP32C3 | RV32 single-core | 400 KB | 4 MB flash | Wi-Fi, BLE, USB serial/JTAG | P; `esp32c3`; compact first RISC-V target |
| ESP32-C6-DevKitC / ESP32-C6 | RV32 HP core plus LP core | 512 KB HP SRAM | Verify module flash variant | Wi-Fi 6, BLE, 802.15.4 | P; `esp32c6`; start Wi-Fi, then separate Thread build |
| XIAO ESP32C6 | RV32 HP core plus LP core | 512 KB | 4 MB flash | Wi-Fi 6, BLE, 802.15.4 | P; `esp32c6`; do not count LP core as extra crypto RAM |
| ESP32-H2-DevKitM / ESP32-H2 | RV32 single-core | 320 KB | 2/4 MB package-flash variants | BLE, 802.15.4; no Wi-Fi | P; `esp32h2`; serial first, then BLE/Thread gateway |

Architecture/SRAM sources: [Espressif series comparison](https://docs.espressif.com/projects/esp-idf/en/v5.0/esp32s3/hw-reference/chip-series-comparison.html), [ESP32-H2](https://www.espressif.com/en/products/socs/esp32-h2). Small-board memory/connectivity sources: [XIAO C3](https://wiki.seeedstudio.com/XIAO_ESP32C3_Getting_Started/), [XIAO C6 comparison](https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/). Board software listings: [Zephyr Espressif catalogue](https://docs.zephyrproject.org/latest/boards/espressif/index.html). The old version in the comparison URL is a hardware reference, not the recommended SDK version.

Additional Espressif candidates: **ESP8684/ESP32-C2** (RV32, 272 KB SRAM; C boundary), **ESP32-C5** (RV32 HP/LP, 384 KB; dual-band Wi-Fi), and **ESP32-P4** (dual RV32 HP cores, 768 KB; no integrated radio) expand the resource/transport matrix. Exact development-board flash, SDK release support and companion-radio topology must be resolved before admission. P4 is an upper-resource reference, not an obvious minimum endpoint. Newer C61/S31/H4 families are discovery candidates, not claimed verified ports here. Consult the current [Espressif board-selection table](https://docs.espressif.com/projects/esp-techpedia/en/latest/esp-friends/get-started/board-selection.html) and [2026 product overview](https://www.espressif.com/sites/all/themes/espressif/images/about-espressif/About%20Company_2026_EN.pdf). This avoids inventing interchangeable specifications for boards with similar names.

### 3.2 Arm Cortex-M0+ and selectable Arm/RISC-V Pico devices

| Physical board | MCU / architecture | SRAM | On-board flash | Transport | Rating / route |
|---|---|---:|---:|---|---|
| Raspberry Pi Pico / Pico H | RP2040, dual M0+ | 264 KB | 2 MB | USB/UART/SPI; no radio | P; Pico SDK C/C++; serial gateway |
| Raspberry Pi Pico W / WH | RP2040, dual M0+ | 264 KB | 2 MB | 2.4 GHz Wi-Fi/Bluetooth via CYW43439 | P; Pico SDK + CYW43/lwIP; measure stack overhead |
| Raspberry Pi Pico 2 | RP2350; select M33 or Hazard3 RV32 pair | 520 KB | 4 MB | USB/UART/SPI; no radio | P; two separate architecture builds, not four active cores |
| Raspberry Pi Pico 2 W | RP2350; select M33 or Hazard3 RV32 pair | 520 KB | 4 MB | 2.4 GHz Wi-Fi/Bluetooth | P; Pico SDK, Arm first, then RISC-V |
| Arduino Nano 33 IoT | SAMD21 Cortex-M0+ host | 32 KB | 256 KB host flash | NINA Wi-Fi/BLE coprocessor, USB | B; endpoint-only research after major memory reduction |

Sources: [Pico product specifications](https://www.raspberrypi.com/products/raspberry-pi-pico/), [Pico 2 specifications](https://www.raspberrypi.com/products/raspberry-pi-pico-2/), [Nano 33 IoT](https://store.arduino.cc/products/arduino-nano-33-iot). Header-only variants do not add memory. The Nano's radio-module RAM is not SAMD21 heap. Moving PQC to the radio module changes which processor is being benchmarked.

RP2040 needs a carefully reviewed entropy source for live key generation; do not equate SDK convenience random APIs with a proven cryptographic entropy service. Deterministic test vectors are fine for correctness-only runs. RP2350 adds security facilities, but the port must still prove that the selected SDK entropy path is correctly configured.

### 3.3 Nordic Cortex-M4/M33 wireless families

| Physical board | Main crypto CPU | Nominal application RAM / code storage | Radio / transport | Rating / build route |
|---|---|---|---|---|
| nRF52 DK (nRF52832) | M4F | 64 KiB / 512 KiB flash | BLE; UART | C; `nrf52dk/nrf52832`; radio-off first |
| nRF52833 DK | M4F | 128 KiB / 512 KiB flash | BLE, 802.15.4; USB/UART | C; `nrf52833dk/nrf52833` |
| nRF52840 DK | M4F | 256 KiB / 1 MiB flash | BLE, 802.15.4; USB/UART | P; `nrf52840dk/nrf52840` |
| nRF52840 Dongle | M4F | Same SoC capacity; bootloader reduces usable flash | BLE, 802.15.4; USB | P; establish DK port first; preserve bootloader or use SWD |
| Arduino Nano 33 BLE Rev2 | nRF52840 M4F | 256 KB / 1 MB flash | BLE; USB | P; pinned Arduino board package; identify runtime overhead |
| XIAO nRF52840 / Sense | nRF52840 M4F | 256 KB / 1 MB internal flash | BLE; USB | P; board-specific bootloader/pins; disable Sense peripherals initially |
| nRF5340 DK | M33 application core | 512 KB / 1 MB flash; separate network core 64 KB / 256 KB | BLE, 802.15.4; USB/UART | P; `nrf5340dk/nrf5340/cpuapp`; coordinated network image |
| nRF54L15 DK | M33 application core | 256 KB RAM / 1.5 MB NVM | BLE, 802.15.4; UART/debug | P; `nrf54l15dk/nrf54l15/cpuapp`; pin supported SDK |
| nRF9160 DK | M33 application processor | Board target/secure split must be recorded; nominal 256 KB RAM, 1 MB flash | LTE-M/NB-IoT; UART | P; nRF Connect SDK modem integration; separate radio attach cost |

Primary software/hardware references: [nRF52 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf52dk/doc/index.html), [52833 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf52833dk/doc/index.html), [52840 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf52840dk/doc/index.html), [5340 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf5340dk/doc/index.html), [5340 memory](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/chapters/soc_overview/doc/soc_overview.html-memory), [54L15 product](https://www.nordicsemi.com/Products/nRF54L15), [54L15 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf54l15dk/doc/index.html), [9160 DK](https://docs.zephyrproject.org/latest/boards/nordic/nrf9160dk/doc/index.html), [Nano BLE Rev2](https://store.arduino.cc/products/nano-33-ble-rev2), [XIAO family](https://wiki.seeedstudio.com/SeeedStudio_XIAO_Series_Introduction/).

Do not sum nRF5340 cores' memory into one crypto arena. The current Zephyr application-core target documents 448 KiB RAM rather than the full nominal 512 KB; inspect shared-memory reservations. nRF54L15 stores code in NVM; do not casually label all NVM as conventional flash. DK alternate targets can emulate smaller family configurations; a DK configured for another SoC is not physical evidence from that smaller silicon.

### 3.4 STM32, NXP and other Arm devices

For the following STM32 boards, the board name links to the actual Zephyr board documentation, including supported peripherals and flashing. The build selector shown is the board base name; confirm any required qualifier in the pinned release with `west boards`.

| Physical board / MCU | Architecture | RAM / flash | Transport | Rating / device-specific integration |
|---|---|---|---|---|
| [NUCLEO-L432KC](https://docs.zephyrproject.org/latest/boards/st/nucleo_l432kc/doc/index.html) | M4F | 64 KiB / 256 KiB | UART, external radio | C; `nucleo_l432kc`; low-RAM endpoint; ST-LINK |
| [NUCLEO-F401RE](https://docs.zephyrproject.org/latest/boards/st/nucleo_f401re/doc/index.html) | M4F | 96 KB / 512 KB | UART/USB capability; external radio | C; `nucleo_f401re`; no assumed hardware RNG |
| [NUCLEO-F411RE](https://docs.zephyrproject.org/latest/boards/st/nucleo_f411re/doc/index.html) | M4F | 128 KB / 512 KB | UART/USB capability; external radio | C; `nucleo_f411re`; useful M4 baseline; entropy adapter required |
| [NUCLEO-F446RE](https://docs.zephyrproject.org/latest/boards/st/nucleo_f446re/doc/index.html) | M4F | 128 KB / 512 KB | UART/USB/CAN capability; external radio | C; `nucleo_f446re`; record clock tree; do not assume RNG |
| [NUCLEO-L476RG](https://docs.zephyrproject.org/latest/boards/st/nucleo_l476rg/doc/index.html) | M4F | 128 KB silicon / 1 MB; Zephyr default target lists 96 KiB RAM | UART/USB capability; external radio | C; `nucleo_l476rg`; explicitly map additional SRAM bank |
| [NUCLEO-U575ZI-Q](https://docs.zephyrproject.org/latest/boards/st/nucleo_u575zi_q/doc/index.html) | M33 | Zephyr target 768 KiB / 2 MiB | USB/UART; external radio | P; `nucleo_u575zi_q`; record secure/nonsecure memory split |
| [NUCLEO-H563ZI](https://docs.zephyrproject.org/latest/boards/st/nucleo_h563zi/doc/index.html) | M33 | 640 KB / 2 MB | Ethernet, USB/UART | P; `nucleo_h563zi`; native Ethernet gateway client |
| [NUCLEO-H743ZI](https://docs.zephyrproject.org/latest/boards/st/nucleo_h743zi/doc/index.html) | M7 | Zephyr target 512 KiB / 2 MiB; other RAM banks require explicit accounting | Ethernet, USB/UART | P; `nucleo_h743zi`; caches/DMA and linker placement matter |
| [Adafruit Feather M4 Express](https://www.adafruit.com/product/3857) / SAMD51J19 | M4F | 192 KB / 512 KB internal flash | USB/UART; add radio | C/P; Adafruit SAMD package; keep external storage separate from code flash |
| [Teensy 4.0](https://www.pjrc.com/teensy/techspecs.html) / i.MX RT1062 | M7 | 1,024 KB / 2 MB board flash | USB/UART/SPI; no integrated radio | P; Teensyduino; ITCM/DTCM/OCRAM accounting |
| [Teensy 4.1](https://www.pjrc.com/store/teensy41.html) / i.MX RT1062 | M7 | 1,024 KB / 8 MB board flash; reserved flash reduces application space | USB/UART; Ethernet requires connection hardware | P; Teensyduino; do not enable optional PSRAM initially |
| [FRDM-MCXN947](https://docs.zephyrproject.org/latest/boards/nxp/frdm_mcxn947/doc/index.html) | dual M33 | Nominal 512 KB SRAM / 2 MB internal flash; bank/ECC/core allocation reduces available arena | Ethernet/USB/UART options | P; `frdm_mcxn947/mcxn947/cpu0`; MCUXpresso or Zephyr; core 0 first |
| [CC1352P LaunchPad family](https://www.ti.com/product/CC1352P) | M4F | 80 KB main SRAM + 8 KB cache / 352 KB flash | Sub-GHz and 2.4 GHz protocols; UART | C; TI SimpleLink SDK + supported RTOS; choose exact RF-band board |

The L476 silicon total is confirmed by [ST's device page](https://www.st.com/en/microcontrollers-microprocessors/stm32l476rg.html). MCXN947 silicon data are in [NXP's datasheet](https://www.nxp.jp/docs/en/data-sheet/MCXNP184M150F70.pdf). A Zephyr page may show an external-QSPI target or just one RAM bank: do not turn that into a false claim about internal memory. On CC1352P, the advertised 88 KB includes cache; count cache as working RAM only if the chosen configuration makes it available, and record the execution penalty.

### 3.5 Very small boundary devices and expansion rules

| Hardware | Architecture / typical memory from manufacturer | Useful role |
|---|---|---|
| Arduino Uno R3 / classic Nano, ATmega328P | AVR 8-bit; 2 KB SRAM / 32 KB flash | B; sensor/transport companion, not the unchanged full PQC application |
| Arduino Mega 2560 | AVR 8-bit; 8 KB SRAM / 256 KB flash | B; specialized low-memory research, not a first full application target |
| XIAO SAMD21 | M0+; 32 KB SRAM / 256 KB flash | B; verification-only or reduced-memory experiments after a larger Arm port |

Sources: [Arduino memory guide](https://github.com/arduino/docs-content/blob/main/content/learn/03.programming/06.memory-guide/memory-guide.md), [Seeed XIAO comparison](https://wiki.seeedstudio.com/SeeedStudio_XIAO_Series_Introduction/). These are not mathematical impossibility claims: specialized streamed implementations can differ radically from this codebase. The existing 64 KiB reserved task stack alone rules out an unchanged build on these devices.

Other practical families worth adding after a representative campaign include STM32WB/WBA (BLE/802.15.4 variants), STM32WL (sub-GHz), Silicon Labs EFR32, Renesas RA, Microchip PIC32/SAM, and additional NXP MCX/LPC parts. Admit a specific board only after recording its exact SKU, manufacturer datasheet, linker-visible RAM, supported SDK release, entropy source, debugger, and transport driver. Do not assign family-wide RAM values or claim an unverified SDK target. The [Zephyr board inventory](https://docs.zephyrproject.org/latest/boards/index.html) is a discovery index, not proof that every peripheral or this PQC application works.

## 4. Common porting contract

Keep the original ESP32 implementation as the baseline. `ports/zephyr/` and `ports/pico/` now contain initial source integrations sharing `ports/common/selftest.c` and the pinned crypto sources. They are not target-SDK or hardware validated. Both select the low-RAM ML-DSA configuration, so compare them separately from the original baseline.

Reuse these files:

- `shared/crypto_adapter.c` and `.h`: fixed-set API and context.
- `third_party/mlkem-native/mlkem/mlkem_native.c` and corresponding headers.
- `third_party/mldsa-native/mldsa/mldsa_native.c` and corresponding headers.
- `firmware/components/firmware_verify/`: manifest policy and streaming verifier.
- `firmware/components/protocol/`: wire-format reference; currently ESP/lwIP/mbedTLS-dependent.
- Host signer, protocol, fixtures and result-processing scripts.

Provide per-platform implementations of secure `randombytes`, monotonic time, optional cycle count, bounded logging, operation markers, failure/reset capture, and transport read/write with deadlines. Treat RNG failure as fatal to the operation. Compile one RNG implementation only. A `rand()`, timestamp, unconditioned ADC sample or public deterministic seed is not an acceptable live-key source.

Compile baseline portable C with the parameter definitions already in `firmware/components/crypto_adapter/CMakeLists.txt`: `MLK_CONFIG_PARAMETER_SET=512` and `MLD_CONFIG_PARAMETER_SET=44`. Use matching headers and namespaces. Preserve C linkage when called from C++. Do not enable an optimized backend based merely on the CPU name; prove instruction-set, alignment and compiler support and rerun correctness tests.

Start one crypto operation at a time. Preallocate bounded buffers; reuse scratch only after its lifetime ends. Keep immutable verification fixtures/public keys in read-only flash when the architecture supports it. Measure whether the compiler/runtime copies them into RAM. Keep task, interrupt and library stacks distinct. On 64–128 KiB targets, the ESP32 task-stack configuration must be replaced with a measured budget before any network stack is added.

The current wire/parser and verifier have ESP/mbedTLS dependencies. Port sockets, entropy calls, hash/HKDF/GCM bindings and error paths; do not assume that adding the shared C files alone produces a network-capable firmware.

## 5. Builds and device-specific integration

### 5.1 Reproduce the current host and ESP32 baseline

From the project root, with the existing virtual environment activated (or create one using the README):

```sh
. .venv/bin/activate
python scripts/fetch_dependencies.py --check
make
make test
make demo
make benchmark
```

Keep the run directory printed by the benchmark. `make test` includes the upstream vector script and project tests. Reproduction can require network/tool installation on a clean machine; the guide itself does not install dependencies or change pinned versions.

For the existing ESP32 build:

```sh
export IDF_TOOLS_PATH="$PWD/.toolchains/espressif"
. .toolchains/esp-idf/export.sh
idf.py -C firmware build
idf.py -C firmware size
idf.py -C firmware menuconfig
# Disable PQC simulation labeling for actual hardware; set board/network options.
idf.py -C firmware build
idf.py -C firmware -p /dev/cu.YOUR_BOARD flash
```

A separate terminal from the project root:

```sh
. .venv/bin/activate
python scripts/collect_serial.py /dev/cu.YOUR_BOARD results/raw/physical-esp32-001
```

Choose a unique output directory and actual serial port. Do not run a monitor and collector simultaneously. Record the firmware hash after the final configuration/build. `idf.py size` reports linked sections, not peak total RAM. These commands use the installed project toolchain; on another machine install pinned ESP-IDF using its official setup documentation.

For an additional ESP family, make an isolated copy/worktree or separate port directory and preserve the original `sdkconfig`. A **template after copying the firmware** is:

```sh
# Run inside the new port copy, with the appropriate IDF environment active.
idf.py set-target esp32c3
idf.py menuconfig
idf.py build
idf.py size
idf.py -p /dev/cu.YOUR_BOARD flash monitor
```

Substitute `esp32s2`, `esp32s3`, `esp32c6`, or `esp32h2` from the catalogue. Target availability must be checked against the chosen IDF release; newer chips may require a separately pinned SDK. `set-target` resets configuration: never use it casually on the baseline directory. Replace fixed `esp32` firmware target-policy strings and regenerate board-appropriate test manifests. For S3/XIAO variants explicitly set flash size, flash mode and PSRAM mode from the exact board specification. USB CDC, USB serial/JTAG and external UART bridges enumerate differently.

For C3/C6/H2, replace any Xtensa cycle-counter code with the supported RISC-V/IDF path. H2 has no Wi-Fi: leave the current Wi-Fi component disabled and implement serial/BLE/Thread transport. For classic ESP32, the existing internal entropy-source setup must not overlap ADC use; the RF or internal entropy source must be active as required by the SDK. Check target-specific rules rather than copying classic ESP32 entropy behavior across chips. [Espressif RNG documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/random.html).

### 5.2 Zephyr: Nordic, STM32 and NXP

Install a pinned Zephyr release and compatible SDK according to the [official getting-started guide](https://docs.zephyrproject.org/latest/develop/getting_started/index.html). Save the manifest and toolchain version. Nordic wireless products may be better served by a pinned nRF Connect SDK release; do not mix its modules with an arbitrary upstream Zephyr checkout.

First build a stock `hello_world` for the exact catalogue selector. For example, from a configured Zephyr workspace:

```sh
west boards
west build -p always -b nrf52840dk/nrf52840 zephyr/samples/hello_world
west flash
```

The existing `ports/zephyr/` includes CMake integration, CSPRNG adapter, console configuration and a 24 KiB main stack. This reservation is an initial setting, not a validated stack requirement. Board overlays and transport drivers remain to be added. Timing currently uses kernel uptime ticks converted to microseconds; small operations may quantize to zero. It is not CPU-cycle instrumentation.

In a configured Zephyr workspace, build the existing port using its absolute path:

```sh
west build -p always -b nrf52840dk/nrf52840 /absolute/path/to/project/ports/zephyr -- -DPQC_ENVIRONMENT=hardware
west flash
# A separate build can enable full-role smoke tests:
west build -p always -b nrf52840dk/nrf52840 /absolute/path/to/project/ports/zephyr -- -DPQC_ENVIRONMENT=hardware -DPQC_BENCH_SIGNING=ON
```

Use `PQC_ENVIRONMENT=simulation` for emulation. The default is `unclassified`, deliberately preventing an unconfigured run from becoming hardware evidence. Signing allocates additional static key/signature buffers and needs fresh stack validation. Its single smoke-test iteration is not a statistical benchmark campaign.

Use the exact selectors in section 3. Nordic DKs generally provide an onboard debugger; use the board page's supported runner and its installed tools. STM32 Nucleo uses onboard ST-LINK and supported OpenOCD/STM32CubeProgrammer runners. NXP may use LinkServer, J-Link or pyOCD depending on board firmware and SDK; choose from the actual board page, not a guessed runner.

Device-specific sequence:

- **52832/52833:** reduce logs and buffers; run serial-only first, then BLE. Reserve controller/host RAM before admitting PQC. No Wi-Fi driver is implied.
- **52840 DK:** baseline M4 target; hardware entropy/CSPRNG adapter, serial first; BLE GATT bridge or Thread border router next. Move to **Dongle**, **Nano BLE Rev2**, or **XIAO** only after adapting clocks, bootloader offsets, pins and flashing. DK power measurements do not predict a tiny board's regulator/LED cost.
- **5340:** run PQC on `cpuapp`; build compatible network-core firmware using the SDK's multi-image/sysbuild flow. Preserve shared-memory reservations; do not benchmark the network core accidentally.
- **54L15:** use the application-core target and supported security/entropy drivers; its RISC-V companion is not a drop-in replacement crypto CPU. Record secure-memory and NVM configuration.
- **9160:** integrate modem library, matching modem firmware, SIM/APN and sockets through nRF Connect SDK. Separate local crypto energy from cellular attachment, retransmissions and coverage effects. Modem TLS offload is not evidence of on-CPU PQC.
- **L432/F401/F411/F446/L476:** ST-LINK serial console first. Use a real entropy source where absent, or restrict to labeled deterministic functional tests. For L476 map extra RAM banks deliberately; never equate linker default with total silicon RAM.
- **U575/H563:** preserve TrustZone attribution and secure/nonsecure build details. H563 Ethernet provides an IP path without Wi-Fi. **H743:** record cache policy, DTCM/AXI RAM placement and DMA buffers; compare portable code separately from M7-specific optimization.
- **MCXN947:** run core 0 first with the actual SRAM allocation; enable core 1 only as a new experimental factor. Internal-flash and QSPI-XIP targets are different benchmark configurations.

Zephyr's OS cycle APIs can expose timer ticks rather than CPU instruction cycles; see section 9. The OS's board support does not prove that the proposed application port has been compiled.

### 5.3 Pico SDK: RP2040 and RP2350

Use a pinned [Pico SDK](https://github.com/raspberrypi/pico-sdk), matching submodules, CMake/Ninja and the correct Arm or RISC-V compiler. The existing `ports/pico/` links the shared low-RAM self-test with `pico_stdlib` and USB/UART output. It requires an explicitly supplied reviewed `randombytes` implementation; there is no insecure fallback. Wireless builds still require new CYW43/lwIP integration. Implement the existing protocol with lwIP callbacks or a supported socket layer; the current ESP socket source does not compile unchanged.

With the Pico SDK installed and a reviewed entropy provider available:

```sh
cmake -S ports/pico -B build/pico -DPICO_BOARD=pico -DPQC_ENTROPY_SOURCE=/absolute/path/reviewed_rng.c -DPQC_ENVIRONMENT=hardware
cmake --build build/pico
cmake -S ports/pico -B build/pico-w -DPICO_BOARD=pico_w -DPQC_ENTROPY_SOURCE=/absolute/path/reviewed_rng.c -DPQC_ENVIRONMENT=hardware
cmake --build build/pico-w
cmake -S ports/pico -B build/pico2 -DPICO_BOARD=pico2 -DPQC_ENTROPY_SOURCE=/absolute/path/reviewed_rng.c -DPQC_ENVIRONMENT=hardware
cmake --build build/pico2
cmake -S ports/pico -B build/pico2-w -DPICO_BOARD=pico2_w -DPQC_ENTROPY_SOURCE=/absolute/path/reviewed_rng.c -DPQC_ENVIRONMENT=hardware
cmake --build build/pico2-w
```

Set `PICO_SDK_PATH` according to the SDK setup first. Add `-DPQC_BENCH_SIGNING=ON` for the optional signing smoke test and validate linker stack capacity before execution. Use `-DPQC_ENVIRONMENT=simulation` for a simulated board; the default is `unclassified`. Selecting a W board alone does not enable networking in this port. Load UF2 using BOOTSEL or a supported `picotool`/SWD workflow. For RP2350 RISC-V, use the SDK's `PICO_PLATFORM=rp2350-riscv` configuration with its supported compiler in a new build directory. The selector is documented in the [official Pico examples](https://github.com/raspberrypi/pico-examples/blob/master/README.md). Keep core 1 idle for the first comparison. Use the SDK microsecond timer on RP2040; it has no Cortex-M DWT cycle counter. On wireless boards choose polling/background/lwIP-RTOS mode explicitly, service networking during long operations, and report that mode.

### 5.4 Teensy, SAMD and TI routes

**Teensy 4.0/4.1:** install and pin [Teensyduino](https://www.pjrc.com/teensy/teensyduino.html)/board package and compiler; use the official [Teensy Loader](https://www.pjrc.com/teensy/loader.html) workflow. Wrap the portable C library with C linkage, build a serial self-test, upload with Teensy Loader, then add a measured network library. Check link maps for ITCM/DTCM/OCRAM rather than treating the 1 MB as one heap. Keep board clock fixed and record caches. On 4.1 add the required Ethernet connection hardware; measure it as part of the network setup. Optional PSRAM is a separate experiment.

**Feather M4 Express:** pin Adafruit SAMD support, select the exact M4 board, build the C adapter and serial logger, upload through its bootloader or SWD. Ensure the RNG path is cryptographic and supported by the selected framework. Add external networking only after primitive tests. Its external storage flash is not automatically executable internal flash or an OTA slot.

**Nano 33 IoT/XIAO SAMD21:** use the exact Arduino SAMD/Seeed package and memory map. Remove the ESP32 task design entirely; attempt verification with reduced scratch and serial transport first. The Arduino `random()` API is unsuitable for secret generation. A radio/secure-element chip does not automatically implement ML-KEM or ML-DSA. Log genuine resource failures.

**TI CC1352P:** install the SimpleLink SDK for the exact LaunchPad RF variant, start its documented serial/RTOS example, add the portable C files with the SDK compiler, implement RNG and timing with supported drivers, and flash/debug with the board's XDS probe. Only then integrate the selected BLE/802.15.4/sub-GHz stack. Reserve stack RAM and radio timing; the cache cannot simultaneously be counted as both ordinary RAM and enabled cache without explaining the configuration.

## 6. Minimal ML-KEM/ML-DSA validation workflow

Perform these steps on every compiler/backend/parameter-set configuration before reporting speed:

1. Save source revisions, compiler flags, board identity and ELF/map hashes. Run host vectors first. Bring up serial logging and a watchdog/reset report on the device.
2. Run deterministic known-answer fixtures using **test-only** injected randomness. Include standardized independent coverage from a pinned [NIST ACVP source](https://github.com/usnistgov/ACVP-Server), preserving vector version and context/prehash mode. Adapt the vector format explicitly; it is not a drop-in replacement for the project's upstream fixture script.
3. ML-KEM: keypair → encapsulate → decapsulate → compare 32-byte secrets. Check API return values. Test malformed public keys/lengths at the wrapper boundary. Flip a ciphertext byte: implicit rejection generally returns a pseudorandom shared secret rather than a useful “invalid ciphertext” error. Expect session key confirmation to fail, not necessarily `decapsulate` to return failure.
4. ML-DSA: generate a keypair and sign on the host; verify on the MCU with the exact context. Reject changed message, signature, key, context and invalid lengths. On capable devices add **separate** ML-DSA keygen and signing operations, verify their outputs on the host, and measure signing distributions. The common Zephyr/Pico harness now includes these operations behind `PQC_BENCH_SIGNING=ON`, tested only on the host. Original ESP32 firmware still lacks signing instrumentation. Device repetition/distribution collection remains unfinished.
5. Cross-check MCU KEM output with the host peer using controlled test vectors, then run a live-entropy authenticated exchange. Never include keys/shared secrets in ordinary result logs.
6. Run valid/modified firmware fixtures, wrong target, older version, truncated image, excessive lengths and failed reads. Ensure all errors return without activation.
7. Only after correctness passes, collect timing distributions. Keep a result checksum/validation outside timed sections to prevent dead-code removal.

A new minimal test main can use the existing wrapper calls:

```c
/* Workflow sketch: buffers and platform setup are deliberately omitted. */
rc = pqc_kem_keypair(pk, sk);
if (rc == 0) rc = pqc_kem_enc(ct, ss_a, pk);
if (rc == 0) rc = pqc_kem_dec(ss_b, ct, sk);
/* Assert success and ss_a == ss_b outside the timing bracket. */
/* Verify a public fixture using pqc_verify(sig, msg, msg_len, signer_pk). */
/* Full-role builds additionally call pqc_dsa_keypair() and pqc_sign(). */
/* Erase secret buffers when their lifetime ends. */
```

Do not allocate every possible algorithm's buffers simultaneously to establish minimum memory. Conversely, do not report only the scratch requirement while excluding live keys, transport buffers or interrupt stacks.

## 7. Gateway, MQTT and transport topology

### 7.1 Recommended first topology

```text
MCU sensor + ML-KEM + ML-DSA verification
  | existing authenticated PQC application session
  | Wi-Fi/Ethernet TCP, or a new framed serial/BLE/Thread adapter
  v
Project gateway: authenticate gateway handshake, derive session keys,
receive/decrypt records, enforce sequence/length rules
  | NEW bridge: validate record, queue, publish through Paho
  v
Local Mosquitto broker ----> dashboard / database / benchmark collector

Offline firmware publisher -- signed manifest + image --> transport/cache
                                                         |
                                                         v
                                            MCU verifies before activation
```

The existing gateway authenticates **itself to the device**, not the device to the gateway. An IP address or MQTT topic containing a device name is not device authentication. For experiments tag results by provisioned physical test setup. For deployments add a reviewed device-authentication mechanism and bind identity to the transcript before authorizing per-device topics.

An optional loopback MQTT bridge is implemented in `host/mqtt_bridge.py`, integrated with `host/gateway.py`; live broker validation remains pending. The bridge avoids adding another client stack to the MCU and preserves the current TCP experiment. The gateway is a trusted decryption endpoint; the gateway-to-broker connection has its own security boundary. Running MQTT over ordinary TLS does not by itself provide PQC on that leg. [MQTT 5 specification](https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.html).

### 7.2 Existing MQTT bridge: usage and remaining validation

The bridge validates a bounded telemetry object, uses a bounded volatile queue and publishes with QoS 1, retained false. `requirements-mqtt.txt` pins Paho 2.1.0. It uses the version-2 callback API and reconnect backoff. The gateway calls the bridge after authenticated record decryption and before its encrypted ACK. ACK means **queue acceptance**, not broker delivery. Queue-full closes the session without that ACK. PUBACK events include session, sequence and timestamp. [Paho API](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

```sh
. .venv/bin/activate
python -m pip install -r requirements-mqtt.txt
mosquitto -c experiments/mosquitto-lab.conf -v
# In a second terminal with the same environment:
python -m host.gateway --key .secrets/gateway/secret.key --mqtt --experiment trial --device-label lab-board --max-clients 4
# In a third terminal:
mosquitto_sub -h 127.0.0.1 -t 'pqc-iot/#' -v
```

`experiments/mosquitto-lab.conf` binds only loopback. Remote broker access is unsupported by the bridge until authentication, TLS and ACL settings are implemented. Provisioned device labels are not authenticated identities. The gateway serves at most the configured concurrent clients (1–32); excess connections are closed. [Mosquitto configuration](https://mosquitto.org/man/mosquitto-conf-5.html).

Telemetry topics are `pqc-iot/<experiment>/<device-label>/telemetry`. Consumers must deduplicate by session ID and sequence; queue contents can be lost on shutdown/crash. The bridge waits a bounded time at shutdown and reports unconfirmed messages. Its local schema tests pass, but reconnect, delivery and shutdown behavior have not been proven against a live broker here.

Required live validation: launch broker and subscriber; send a real project device record; correlate encrypted ACK with queue acceptance and PUBACK with delivery; stop/restart broker during queued messages; exceed queue capacity; verify duplicate handling and pending counts; saturate gateway workers and interrupt shutdown. Preserve subscriber and gateway logs. Mosquitto is not installed/on PATH in this environment; no delivery result is claimed.

### 7.3 Transport-specific work

| Transport | Integration | Measurement and constraint |
|---|---|---|
| Wi-Fi/Ethernet TCP | Reuse frame parser; handle partial reads/writes and deadlines | Capture retransmissions, TCP/IP overhead, association and idle costs separately |
| UART/USB CDC | Implement bounded framing (length plus integrity/resynchronization); host bridge carries bytes | State baud rate, framing overhead, USB buffering; cryptography still runs on MCU |
| BLE GATT | Implement chunks with session/message ID, offset, total length and bounded reassembly; host central relays | ATT MTU/connection interval/notifications affect time; BLE is not a native TCP socket |
| Thread/802.15.4 | Supported OpenThread stack plus border router; confirm actual TCP support or specify a new UDP adapter | 6LoWPAN fragmentation, retries, router energy; Thread support does not guarantee project's socket API |
| Raw LoRa/LoRaWAN | Separate protocol design and gateway; keep infrequent key setup distinct from telemetry | Kilobyte signatures incur many fragments; obey local airtime/duty constraints; evaluate practicality before implementing |
| LTE-M/NB-IoT | Modem sockets, APN/SIM and compatible firmware | Separate attachment, coverage, idle timers and modem energy from CPU crypto |

For fragmented transports, reject excessive total length before allocation, expire partial messages, reject overlapping/conflicting fragments, and authenticate the reassembled transcript. A small fragment does not make a multi-kilobyte object disappear from memory; stream only where the algorithm/parser supports it safely.

### 7.4 Current bandwidth baseline and parameter-set growth

The current application frame is 22 bytes: version u8, type u8, session ID 16 bytes, payload length u32. Maximum payload is 4,096 bytes. Suite 0x0001 fixes ML-KEM-512/ML-DSA-44/HKDF-SHA256/AES-256-GCM.

The four-message handshake is:

| Frame | Payload bytes | With 22-byte header |
|---|---:|---:|
| Hello: suite 2 + nonce 32 + KEM public key 800 | 834 | 856 |
| Reply: suite 2 + nonce 32 + KEM ciphertext 768 + ML-DSA signature 2,420 | 3,222 | 3,244 |
| Device confirmation | 32 | 54 |
| Gateway confirmation | 32 | 54 |
| Total | 4,120 | **4,208** |

A protected application record adds 46 bytes: frame header 22 + sequence 8 + GCM tag 16. This excludes TCP/IP, link headers, ACKs, retries, MQTT, TLS and radio association. Binary payloads avoid base64's `4*ceil(n/3)` expansion.

An analogous ML-KEM-768/ML-DSA-65 reply would be 4,431 payload bytes, already over the current 4,096 limit. ML-KEM-1024/ML-DSA-87 would require 6,229. Parameter-set expansion therefore needs new suite negotiation, bounds/framing, buffers, fixtures and host/MCU interop tests, not just compiler definitions. The current wrapper constants and symbol names must also change.

## 8. Firmware verification and safe activation

Current signer usage from the project root:

```sh
# Only for a new publisher key directory; existing keys are not overwritten.
python -m host.signer keygen .secrets/publisher
python -m host.signer sign firmware/build/pqc_iot.bin .secrets/publisher --target esp32 --version 2
```

This produces `.manifest` and `.sig` siblings. Keep publisher and online-gateway keys separate. Provision the publisher public key in trusted firmware or protected storage, not from the same unauthenticated download as the image. Never commit real signing secrets. The existing laboratory gateway keys are disposable lab assets.

The C `pqc_firmware_verify()` accepts manifest/signature lengths, trusted key, target, current version and a bounded read callback. The implementation streams SHA-256 in chunks of at most 1 KiB and verifies a signed manifest containing image metadata/digest. This is pure ML-DSA over the manifest, **not** automatically HashML-DSA over the firmware. Keep the serialization and context exactly compatible with `host/signer.py` and `host/firmware_verify.py`.

A complete new OTA integration must:

1. Download to an inactive slot or external staging storage; reject excessive image length before writing.
2. Verify signature, exact target identity, version policy, length and streaming digest; reject truncated/extra/corrupted content.
3. Protect the trust anchor and current-version/rollback state. A caller-supplied number in RAM is not rollback protection.
4. Atomically mark a verified candidate bootable. Enforce verification in a trusted boot path or equivalent protected mechanism so application bypass cannot install arbitrary firmware.
5. Test power interruption during download, metadata write and activation; recover to a valid image. Commit anti-rollback state at a carefully defined successful-boot point consistent with the recovery policy.
6. Measure verify-only, download-plus-verify and full activation separately.

Stock ROM secure boot or a bootloader supporting other signature algorithms does not automatically support ML-DSA. Do not claim that the project's manifest verifier changes the ROM root of trust. Provisioning irreversible fuses is outside this guide's baseline experiment.

Flash budgeting: bootloader + partition metadata + current application + candidate slot/staging + persistent state + alignment/reserve. A 256 KB device might fit a standalone verifier yet lack space for two complete application slots. Signature/key storage and update metadata count too. Streaming the image reduces RAM demand but does not prove the signature implementation streams all its scratch state.

## 9. Measurement protocol

### 9.1 Experimental matrix and reproducibility

Create one manifest per build/run containing: physical/simulation/host classification; board manufacturer, revision and MCU marking; internal/external memory; CPU clock policy; voltage; OS/SDK/toolchain and flags; library commits and backend; parameter sets and role; linker script/config hashes; ELF/bin hash; entropy mode; radio/protocol settings; cache/PSRAM/core policy; instrument model/calibration; workload; warmups/repetitions; reset/boot ID; pass/fail rules.

Measure in three profiles: (A) isolated primitive with radio off; (B) normal sensor workload with network stack active; (C) complete session/update. Add a firmware baseline without PQC under the same SDK and enabled services. Keep failures and resets; a missing record is not a success. Existing `experiments/pilot.json` provides a host pilot, not a completed multi-board campaign.

Suggested study design, to be approved as experiment parameters rather than claimed results: 10 warmups and at least 100 measured repetitions per operation across 3 physical boots; extend to 1,000 sessions for a reliability campaign. Report median, mean, p95, range, failures and sample counts; use boot-level summaries to avoid pretending all correlated samples are independent. With zero failures in 1,000 independent trials, the rough 95% upper failure-rate bound is 3/1000, not proof of perfect reliability.

Freeze application limits before choosing a winner: latency budget per operation/session, sensor deadline, maximum reserved and peak RAM, application/OTA flash budget, energy per session, minimum success rate, workload, temperature/supply range, and safety margin. A proposed starting reserve is 20% of the usable RAM arena, but this is a study policy, not an algorithm requirement. Report a Pareto set where no single device minimizes all resources.

### 9.2 Time and cycle count

Time just the operation; exclude allocation/setup/formatting/logging unless those are part of the explicitly named measurement. Record RNG-included versus deterministic-core measurements separately. Keep output checks outside brackets and use compiler barriers/observable results. Measure empty-bracket overhead; retain raw samples and state any correction. Capture cold-cache and warm-cache runs separately where meaningful.

| Architecture | Timing/cycle method | Important qualification |
|---|---|---|
| ESP32 Xtensa | `esp_timer_get_time()`; IDF `esp_cpu_get_cycle_count()` where supported | Pin task to one core; fixed frequency; counter wrap and preemption |
| Espressif RV32 | Supported IDF cycle API / hardware CSR implementation | Check counter availability and permissions; do not paste Xtensa assembly |
| Cortex-M3/M4/M7/M33 | DWT CYCCNT if implemented, accessible and enabled | Check debug/security permissions and counter capability; not universal |
| RP2040 M0+ | SDK hardware microsecond timer or configured timer/PIO instrumentation | No DWT CYCCNT; label timer ticks, not CPU cycles |
| RP2350 Hazard3 | Validated RISC-V cycle CSR path or SDK timer | On RV32 use a stable high-low-high read for 64-bit counters |
| Zephyr | `k_cycle_get_32/64`, timing APIs where supported | These may count a timer clock, not CPU cycles; record actual clock source/frequency |
| AVR | Hardware timer; calibrated GPIO/logic-analyzer measurement | Prescaler/timer ticks differ from CPU cycles; handle overflow |

[ESP-IDF performance guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32/api-guides/performance/speed.html), [Zephyr timing semantics](https://docs.zephyrproject.org/latest/kernel/services/timing/clocks.html).

For a 32-bit counter, subtraction modulo 2^32 works only if the interval spans less than one full wrap. At 160 MHz that is about 26.84 seconds; at 600 MHz about 7.16 seconds. Use an extended counter or segment longer operations. Wall time multiplied by nominal CPU frequency is an estimate, not measured cycles, especially with sleep, DVFS or interrupts. Do not disable interrupts for long crypto calls in the normal-workload profile; that hides scheduler/radio failures.

Current MCU logs deliberately contain `cycles: null`. Implement and validate a counter before filling it. Simulator cycles and physical cycles must be separate fields/classes.

### 9.3 RAM, stack and heap

Maintain two views: **reserved capacity** (what must be provisioned) and **observed peak usage** (what happened in a run). Report per bank/core and both internal SRAM and external PSRAM.

- Extract `.data`, `.bss`, read-only placement, stacks, heaps and special memory from ELF/link map and vendor size tools. Initialized `.data` consumes both RAM at runtime and flash for initialization.
- Measure worker stack using supported high-water/canary methods; include interrupt/main/other task stacks. Paint only unused stack regions safely at startup. High-water scans can miss reserved-but-unwritten space, so combine with compiler stack-usage reports and overflow guards.
- ESP-IDF's stack high-water API reports bytes in its FreeRTOS port; upstream FreeRTOS commonly reports stack words. Confirm the port before conversion.
- Track allocator current bytes, peak live bytes, allocation failures and largest contiguous block. Include library-specific arenas and network pools, not just `malloc`.
- A before/after free-heap difference misses temporary allocations freed during the call. Lifetime minimum heap cannot attribute a transient peak to one operation. Reset/isolate measurements or instrument allocations.
- Never add an observed stack-use value to a heap allocation that already includes the entire stack reservation and call it total peak RAM. State the accounting model and avoid double counting.
- Record fragmentation and simultaneous lifetimes: KEM secret key, gateway verification key/signature, transcript, GCM context, RX/TX buffers and sensor queues.

The existing stack estimate and minimum heap are useful diagnostics but not yet a per-operation peak-memory study. Add detailed instrumentation as a distinct build; its overhead may affect speed and flash.

### 9.4 Flash/storage

Save ELF section sizes and actual flashed segment/partition sizes. Run `idf.py size` for ESP-IDF, or the matching toolchain's `size`, `nm` and map analysis for other targets. ELF file length includes debug information and is not application flash consumption. Compare equal-feature baseline versus PQC build; report total and incremental flash. Hold optimization, LTO and logging constant. Report OTA staging separately from executable code and identify external storage.

### 9.5 Energy

Use a physical power instrument with adequate range, bandwidth and burst-current support, such as [Nordic PPK2](https://www.nordicsemi.com/Products/Development-hardware/Power-Profiler-Kit-2), or a calibrated shunt/DAQ. Check instrument limits against the board's radio peaks; do not assume every instrument can supply every board.

Define the measurement boundary: MCU rail alone, module, complete development board, or complete system including external radio. Isolate debugger/USB back-power paths; document LEDs, regulators and sensors. Use GPIO markers to align operation start/end with current traces. Record sample interval, voltage, shunt/instrument settings, calibration and dropped samples. For short operations batch repeats and subtract marker/loop overhead only with a measured baseline.

Compute `E = integral(V(t)*I(t) dt)` in joules; report gross operation/session energy and optionally baseline-subtracted incremental energy, with the baseline window defined. Do not subtract idle twice. Measure radio-off crypto, connected-idle, full handshake, retries and firmware transfer separately. Battery-life estimates additionally need duty cycle, sleep, regulator efficiency and usable battery capacity.

Existing integration command:

```sh
python scripts/integrate_energy.py trace.csv --run-id RUN_ID --instrument METER_MODEL --boundary 'complete development board'
```

Input columns are `time_s,voltage_v,current_a`, using increasing timestamps and physical measurements. Inspect/crop the trace to markers first. Simulator timing, datasheet average current and guessed voltage do not create measured energy.

### 9.6 Network and reliability

Report algorithm object bytes, application-frame bytes, transport bytes from packet capture, and radio/link-layer bytes separately. TCP captures do not reveal every Wi-Fi/802.15.4 retransmission; use an appropriate sniffer for those claims. Record MTU, RSSI/link quality, retries, connection interval or data rate, QoS, topic length, TLS mode and payload encoding.

Stress cases: repeated reconnects, duplicate/reordered/truncated frames, wrong signatures/context, allocation pressure, low RSSI, radio off/on, watchdog service, interrupted firmware transfer, sensor deadline misses and reset recovery. Keep the same synthetic workload for comparison, then add a real sensor in a separate profile. Report hardware failures separately from driver/port defects and unimplemented features.

### 9.7 Suggested result record and comparison policy

```json
{
  "schema_version": 2,
  "run_id": "unique-id",
  "environment": "hardware",
  "board": "exact-sku-and-revision",
  "operation": "ml-dsa-44-verify",
  "backend": "portable-c",
  "firmware_sha256": "measured-hash",
  "iteration": 0,
  "elapsed_us": null,
  "cpu_cycles": null,
  "timer_ticks": null,
  "stack_reserved_bytes": null,
  "stack_observed_bytes": null,
  "heap_peak_live_bytes": null,
  "static_ram_bytes": null,
  "flash_application_bytes": null,
  "energy_j": null,
  "application_bytes": null,
  "captured_wire_bytes": null,
  "status": "NOT_RUN"
}
```

This is the full target schema; only a subset is emitted today. The common port harness emits schema version 2 and an explicit environment, and the analyser supports environment labels and mean latency. Cycle and operation-local memory instrumentation remain unfinished. Extend parsers deliberately and retain raw records. Use null for unavailable measurements. Suggested statuses: PASS, FAIL_CORRECTNESS, FAIL_RAM, FAIL_FLASH, FAIL_DEADLINE, FAIL_RESET, PORT_INCOMPLETE, UNSUPPORTED_TRANSPORT, NOT_RUN. Never classify an unfinished port as a cryptographic impossibility.

Run matched ECDH/ECDSA P-256 benchmarks on the same MCU, SDK, workload, entropy and measurement boundary where supported. Record hardware acceleration and security assumptions. P-256 and the PQC suite are not identical constructions or identical security levels; compare operational costs transparently. Existing Python/OpenSSL host figures are not matched MCU results.

## 10. Simulation, emulation and host execution

| Tool/environment | What it actually represents | Appropriate claims | Claims it cannot establish alone |
|---|---|---|---|
| Native host binaries / existing Python demo | Desktop process executing real C crypto | Vectors, protocol logic, host interoperability | MCU cycles, physical device RAM or energy |
| Espressif QEMU | Emulated supported ESP machine running MCU firmware | Boot, functional code paths, serial regressions | Real RF behavior, entropy quality, physical energy |
| Wokwi | Simulated supported MCU/board/peripherals | Firmware logic, peripheral demo, supported network paths | Physical timing/energy or all real silicon peripherals |
| Renode | Model-based virtual platform/peripherals | Automated firmware integration, modeled multi-node tests | Unmodeled hardware support, analog power, physical reliability |
| Zephyr `native_sim` | Host-native Zephyr test environment | OS/application logic | Specific MCU execution or physical memory constraints |
| BabbleSim-based Nordic tests | Modeled radio/network environment | Protocol/controller scenarios within model support | Real antenna, analog RF or battery evidence |
| Generic QEMU Cortex-M target | A particular emulated Arm machine | Portable Arm functional checks | Arbitrary STM32 board emulation or faithful M4/M33 cycle cost |

Wokwi's current [supported-hardware list](https://docs.wokwi.com/getting-started/supported-hardware) includes multiple ESP32 variants, RP2040/RP2350 and a limited STM32 set. It does not imply that every board in this catalogue is supported. Its Pico 2 entry describes Arm execution; do not infer Hazard3 support. Renode requires an actual machine description and supported peripherals; inspect its platform inventory before promising a board. [Renode project](https://antmicro.com/platforms/renode/).

Existing project QEMU reproduction, using the installed executable path:

```sh
python scripts/run_qemu.py --qemu build/qemu/qemu/bin/qemu-system-xtensa
```

This runner saves flash image, serial output, JSONL and firmware hash. It validates the standalone self-test; it is not evidence of Wi-Fi operation. The pinned QEMU version is in `dependencies.lock`.

For Wokwi, build ESP-IDF firmware, open `firmware/`, and use the extension with `wokwi.toml` pointing to `build/flasher_args.json` and `build/pqc_iot.elf`. For the separate network image change both artifact paths to `build-network/`. Use `Wokwi-GUEST` and the documented host gateway setup for networking; device `localhost` is not the host computer. Keep simulation labeling enabled. Wokwi execution/networking is still pending according to project status.

For any new simulator port, first prove a UART hello-world, then one known-answer crypto operation, then the full self-test. Save emulator version, machine configuration, virtual memory map and test RNG mode. Physical boards, their simulated models, and native host builds must have separate rows in reports.

## 11. Phased rollout with explicit acceptance gates

| Phase | Work | Reproducible deliverable and exit gate |
|---|---|---|
| 0: freeze | Inventory actual boards; define endpoint/full roles and budgets; preserve PDF and original plan | Study manifest, dependency pins and exact board SKUs; no unknown budget hidden behind “feasible” |
| 1: reproduce | Existing host tests/demo and ESP32 build/QEMU | Raw logs, hashes and expected success/rejection outcomes; failures resolved or documented |
| 2: physical baseline | Flash original ESP32; validate RNG, serial and Wi-Fi | Three boots, correct session/image rejection, reset causes, physical device label |
| 3: measurement | Cycle/timer instrumentation, stack/heap accounting, baseline flash and marked power traces | Calibration/overhead evidence; gross and incremental measurements clearly separated |
| 4: two architecture ports | C3 RISC-V and nRF52840 Arm; serial first then radio | Host-device cross-checks and same-operation datasets; SDK configurations committed |
| 5: compact expansion | Pico 2 W, XIAO/compact Nordic derivatives | Board-specific pin/boot/memory changes verified; no transplanted DK energy claims |
| 6: resource boundary | L432KC, 52832, SAMD21; shrink stack/arena/flash budgets on larger boards | Nearest passing and failing configurations, fault evidence, preserved failed builds |
| 7: application transport | MQTT bridge; BLE/Thread as selected; optional persistent sessions | Queue/reconnect tests, identity limitations documented, captured bytes and end-to-end timings |
| 8: firmware lifecycle | Staging, trusted verification, rollback storage and recovery | Tamper/rollback/power-loss tests; activation distinct from verify-only results |
| 9: expanded algorithms | ML-KEM-768/1024, ML-DSA-65/87; signing; low-RAM/optimized backends | New suite/framing bounds, vectors, per-role memory and latency distributions |
| 10: final campaign | Matched classical comparison, workload/endurance, energy/bandwidth | Complete raw dataset and analysis; minimum reported only among tested passing configurations |

Resource sweeps on a large board are **emulated constraints on real hardware**, not measurements of a smaller chip's energy or CPU behavior. Reduce linker arena/stack budgets with guard checks; retain allocator failures and overflow evidence. A smaller clock setting is not another MCU architecture.

Do not combine algorithm changes, OS changes, compiler optimization and radio changes in one comparison. Change one factor at a time before a broader factorial campaign. Keep portable-C baseline results separate from each platform's best optimized result.

## 12. Suggested repository additions and handover checklist

Current and proposed paths are distinguished below:

```text
ports/zephyr/                 # EXISTS: source integration; SDK build/networking pending
ports/pico/                   # EXISTS: serial integration; reviewed external RNG required
ports/teensy/                 # PROPOSED: not implemented
host/mqtt_bridge.py           # EXISTS: loopback bridge; live validation pending
experiments/hardware/         # EXISTS: campaign template; unknown limits remain null
reports/boards/               # PROPOSED: physical board inventory/evidence
results/raw/<run-id>/         # manifests, serial, traces, packet captures, hashes
```

Preserve existing file roles and backward compatibility of result readers. Record why an unavailable measurement is null. Version the benchmark schema when adding fields.

- [ ] PDF requirements mapped to measurable acceptance criteria.
- [ ] Exact physical board, silicon revision, flash/PSRAM SKU and supply recorded.
- [ ] Compiler/SDK/libraries/configuration pinned; build and flashed image match.
- [ ] All required operations pass standardized/interoperability and negative tests.
- [ ] Entropy configuration verified; deterministic tests clearly labeled.
- [ ] Endpoint verification and optional signing roles measured independently.
- [ ] Reserved versus observed RAM, per-bank memory and stack units documented.
- [ ] CPU cycles versus timer ticks distinguished; counter wrap handled.
- [ ] Physical energy boundary and calibrated trace alignment documented.
- [ ] Application bytes versus captured link/transport bytes distinguished.
- [ ] Firmware verification versus boot activation/rollback enforcement distinguished.
- [ ] Gateway authentication versus device authentication distinguished.
- [ ] Host, simulation and hardware results never merged without environment labels.
- [ ] Failed/unfinished configurations retained with an honest cause.
- [ ] Minimum conclusion states the workload, algorithm role, budgets and tested population.

## 13. Source use and maintenance

Links throughout this guide point to manufacturer documentation, standards bodies, SDK maintainers or original software projects. Live pages were checked on the preparation date; they can subsequently change. Hardware data and software target selectors should be archived with the exact campaign release. Where a source reports a family maximum or a default linker bank rather than the exact board SKU, this guide says so instead of inventing an available-heap value.

The practical output of the study is a reproducible measured boundary: for example, “configuration X completed role Y under workload Z with these reserves and limits,” accompanied by the nearest failing configuration. This guide provides the implementation path; it does not predeclare that boundary.

## December 2026 evidence update

The original ESP32 has two full-profile physical captures and one classical capture.
Both full boots passed the valid-image and tamper checks. Both wireless sessions failed.
The project report includes per-boot signing distributions and counter checks.
The independent host vector target is `make test-acvp`. Target-SDK execution on
Zephyr/Pico, instrumented physical energy, and campaign admission remain open.

New capture folders under `results/raw/` include environment, target, profile,
UTC capture time and an eight-character hexadecimal ID. Read `timestamp_source`
in migrated manifests before treating a historical timestamp as a start time.
Use `python3 scripts/rename_runs.py` to copy old runs and
`python3 scripts/merge_board_results.py` to regenerate merged ESP32 tables.
The board-wide CSV includes the classical profile, which is also exported separately.
Use the event type and operation fields to distinguish startup and diagnostic
events from measured iterations.
