# Run the PQC IoT lab on a physical ESP32

These steps assume an original ESP32 development board with an onboard USB connector and regulator, such as an ESP32-WROOM-32 DevKit. Check the module marking first. ESP32-C3 and ESP32-S3 use different firmware targets. A bare module requires its own regulated supply, USB-UART adapter, and boot circuit. Use the board-specific schematic before wiring a bare module.

## Wiring and communication

```text
 Mac USB port ── USB data cable ── ESP32 development board
                                   └─ Onboard USB/UART and power regulator
      │                                       │
      │  Flash and serial measurements        └─ Wi-Fi (2.4 GHz)
      │                                              │
      └─ Python gateway :8765 ── local router/AP ──────┘
          ML-DSA private key       Encrypted TCP
```

Connect the board directly to the Mac with a USB data cable. Leave the GPIO headers free. The current firmware generates synthetic telemetry, so this circuit requires no external sensor. USB powers the dev board and carries flash and serial traffic. Wi-Fi carries the PQC session and its encrypted telemetry. The browser console runs the host experiments separately.

After plugging in, list the ports and identify the new device. Names may include `usbserial`, `usbmodem`, `SLAB_USBtoUART`, or `wchusbserial`.

```sh
.venv/bin/python -m serial.tools.list_ports -v
```

If no new port appears, try another known data cable and a direct USB port. Check **System Information → USB** for the USB device. Check the exact USB bridge and its vendor documentation if the device appears in USB but no serial port appears. [Espressif serial connection guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/establish-serial-connection.html)

## Hardware CLI quick start

Run these commands from the repository root. Replace the example serial port
with the port shown after plugging in the board.

```sh
hardware-lab/esp32 ports
hardware-lab/esp32 build
PORT=/dev/cu.usbserial-0001
hardware-lab/esp32 flash "$PORT"
hardware-lab/esp32 capture "$PORT"
# Reset the ESP32 to capture a complete boot. Stop capture with Ctrl-C.
hardware-lab/esp32 summary
```

For encrypted telemetry, run `hardware-lab/esp32 configure` and save the local
SSID, password, and Mac LAN IP under **PQC IoT experiment**. Start
`hardware-lab/esp32 gateway MAC_LAN_IP` in another terminal, using the actual
address. Then run `hardware-lab/esp32 flash "$PORT" wifi` and capture the results.
The offline profile remains the default when no profile is specified.

## Prepare the Mac and gateway trust anchor

Run the commands from the repo root. This checkout already has a host Python environment, pySerial, and ESP-IDF 5.5 tooling. The installed ESP-IDF environment expects Apple Python 3.9, so place the system directories first before running the activation script.

```sh
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
export IDF_TOOLS_PATH="$PWD/.toolchains/espressif"
. .toolchains/esp-idf/export.sh
idf.py --version
make
```

On a fresh Mac, install ESP-IDF v5.5.1 and the ESP32 target toolchain, create `.venv`, install `requirements.txt` and `pyserial`, and fetch the pinned dependencies using `.venv/bin/python scripts/fetch_dependencies.py`. [ESP-IDF installation](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32/get-started/index.html)

The Mac already has a local gateway keypair. For a new checkout, create it once with `.venv/bin/python -m host.signer keygen .secrets/gateway`. Provision the public half into the firmware before building the network profile.

```sh
.venv/bin/python scripts/provision_gateway.py .secrets/gateway/public.key
```

Keep `.secrets/gateway/secret.key` on the Mac. The firmware embeds only the gateway public key from the generated, ignored header. Enter the Wi-Fi credentials in the local build configuration and keep the configured build directory private because it contains those credentials.

## Build and flash the standalone hardware profile

```sh
idf.py -C firmware -B "$PWD/build/esp32-offline" \
  -D SDKCONFIG="$PWD/build/esp32-offline/sdkconfig" \
  -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;$PWD/hardware-lab/esp32.defaults" build
PORT=/dev/cu.REPLACE_WITH_BOARD_PORT
idf.py -C firmware -B "$PWD/build/esp32-offline" -p "$PORT" flash
```

The local defaults mark measurements as hardware. Confirm that the selected board is yours and that overwriting its existing application is intended before flashing. If the loader cannot connect, hold BOOT, tap EN or RESET, then release BOOT and retry. Close any serial monitor using the same port. [Espressif flash guide](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/get-started/start-project.html)

## Enable encrypted Wi-Fi telemetry

1. Put the Mac and board on a trusted LAN with a 2.4 GHz SSID available to the ESP32. Get the Mac’s LAN IP from **System Settings → Network → Wi-Fi → Details → TCP/IP**. The ESP32 must be able to reach this address. Guest networks with client isolation can block it.
2. Start the gateway in a separate terminal from the project root. Bind it to the Mac’s LAN IP. Keep this terminal open.

   ```sh
   MAC_LAN_IP=192.168.1.20
   .venv/bin/python -m host.gateway --key .secrets/gateway/secret.key \
     --bind "$MAC_LAN_IP" --port 8765
   ```

3. In the ESP-IDF terminal, open a separate network build configuration.

   ```sh
   idf.py -C firmware -B "$PWD/build/esp32-network" \
     -D SDKCONFIG="$PWD/build/esp32-network/sdkconfig" \
     -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.network;$PWD/hardware-lab/esp32.defaults" menuconfig
   ```

4. Under **PQC IoT experiment**, verify that networking is enabled and **Label output as simulation** is disabled. Set the 2.4 GHz SSID and password, the actual Mac LAN address, and port `8765`. Save and exit.
5. Build and flash the network firmware.

   ```sh
   idf.py -C firmware -B "$PWD/build/esp32-network" build
   idf.py -C firmware -B "$PWD/build/esp32-network" -p "$PORT" flash
   ```

The board runs the benchmarks and image verification first, then joins Wi-Fi and sends a protected synthetic reading. Expect a decoded sensor line on the Mac and a serial `gateway_session` event with `status` equal to `PASS`. Reset the board to run another session. If the exchange fails, check the board serial log, the Mac gateway output, LAN reachability on TCP 8765, and whether the flashed public key matches the running gateway’s keypair.

## Capture and analyze physical results

After flashing, start the collector, then tap EN/RESET so it captures the entire boot. Watch the gateway terminal if the network image is running.

```sh
.venv/bin/python scripts/collect_serial.py "$PORT" results/raw --profile network
```

Wait for both image-validation decisions and, with networking enabled, the gateway-session event. Capture at least three independent boots. Stop with Ctrl-C after the final run and generate the CSV.

```sh
mkdir -p results/processed
.venv/bin/python scripts/merge_board_results.py
```

Check that benchmark records say `hardware`, both image checks pass, and the modified image is rejected. Record the board model, power source, build hash from the serial log, Wi-Fi profile, sample counts, latency, sensor deadline misses, and stack and heap observations with the CSV. Energy measurement requires physical voltage and current traces. The firmware logs alone provide timing and memory observations.

See the [project report](PROJECT_REPORT.md) for the protocol architecture and the interpretation of emulator and physical measurements.

## Linux terminal workflow for physical benchmarks

Use an original ESP32 development board and a USB data cable. From the project root on Debian or Ubuntu, run the following once. The installer uses sudo for OS packages and installs Python dependencies and the ESP-IDF v5.5.1 toolchain in the checkout.

```bash
hardware-lab/esp32 setup-linux
hardware-lab/esp32 ports
PORT=/dev/ttyUSB0                 # replace with the listed board port, e.g. /dev/ttyACM0
hardware-lab/esp32 check "$PORT"
```

The connection check talks to the ESP32 ROM loader and resets the board. If Linux reports permission denied, check the serial device's owning group with `ls -l "$PORT"`. On systems using dialout, run `sudo usermod -aG dialout "$USER"`, then log out and back in.

Each install command replaces the selected board's application. Each benchmark command resets and measures the installed application without flashing. Close any other serial monitor first.

```bash
hardware-lab/esp32 install-pqc "$PORT"
hardware-lab/esp32 check-pqc "$PORT"
hardware-lab/esp32 bench-pqc "$PORT"

hardware-lab/esp32 install-classical "$PORT"
hardware-lab/esp32 bench-classical "$PORT"
```

The PQC check requires a fresh boot, passing hardware-tagged ML-KEM/ML-DSA measurements, and both firmware verification decisions. The classical image uses mbedTLS P-256 ECDSA key generation, signing, and verification. Each default benchmark uses ten warm-ups and 100 measured iterations. Compare successful signature verification across profiles. The classical suite covers signatures only, so it provides no classical key-exchange timing. To restore the PQC application after the comparison, repeat the install-pqc command.

Each capture prints its own results directory under `results/raw/hw_esp32_*/`. Its `events.csv` includes every structured event and every reported column, including boot metadata, iterations, timing, heap, status and error codes where available. Blank fields indicate values the firmware did not report. Serial logs and JSONL accompany the CSV. A failed or interrupted capture can contain partial data. Use a zero command exit status to identify completed runs. Run `hardware-lab/esp32 summary` for a merged event table in `results/processed/by-board/esp32.csv`.

## Install and verify the full PQC hardware profile

For an original ESP32, the full profile combines ML-KEM-512 key generation, encapsulation and decapsulation, ML-DSA-44 key generation, signing, verification and modified-signature rejection, signed firmware checks, and a gateway-authenticated encrypted Wi-Fi exchange.

```bash
hardware-lab/esp32 ports
PORT=/dev/ttyUSB0                     # substitute the listed ESP32 port
hardware-lab/esp32 configure full
```

In **PQC IoT experiment**, enter the board's Wi-Fi SSID and password and the gateway computer's LAN IP. Keep networking and ML-DSA signing enabled and simulation disabled. Save and exit. Keep the gateway running in a second terminal using its actual LAN IP.

```bash
hardware-lab/esp32 gateway 192.168.1.20
```

Flash the selected board, then verify a fresh boot. Flashing replaces its current application.

```bash
hardware-lab/esp32 install-full "$PORT"
hardware-lab/esp32 check-full "$PORT"
```

The verifier waits for all seven measured operations in every repetition, both expected firmware verification decisions and the successful gateway session. It saves serial, JSONL and CSV evidence in the printed run directory. Use `hardware-lab/esp32 build full` for a compile-only check.

## Check the complete system on Linux

With the full firmware installed and the gateway running, execute
`hardware-lab/esp32 system-check "$PORT"`. It first probes the original ESP32
over USB, verifies pinned crypto dependencies, runs the host vectors, tests and
demo, then resets the board for a fresh full-profile capture. The final PASS
requires all stages to succeed. The command preserves the installed firmware.
The board stage prints the directory containing its serial log, JSONL and CSV.
Close other serial monitors first. If access is denied, check the port group
with `ls -l "$PORT"` and use the serial permission instructions above.

### Physical campaign captures

Configure the real 2.4 GHz AP and reachable gateway with `hardware-lab/esp32 configure full`.
Start `hardware-lab/esp32 gateway LAN_IP` before reset. The station emits association,
disconnect reason and IP events. A gateway failure after `got_ip` calls for checking
LAN routing, AP isolation, the listener, and the provisioned public key. Three independent
power cycles with the same ELF and a successful authenticated ACK on each are required
for the wireless campaign. A changed build starts a new series.

Use the power-marker setting only for wired instrument runs. Select an unused output GPIO
suitable for the exact board. Each pulse brackets one primitive, including warmups, in
firmware loop order. The signing-only tail uses the last generated key. Capture separate
connected-idle and session traces with separately identified boundaries. Store the raw
meter trace as `trace.csv`, record its rail, instrument, calibration, sample rate and
drop count in the acquisition manifest, then integrate a cropped copy with
`scripts/integrate_energy.py`. Reserve null for unmeasured energy.
