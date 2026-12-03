# Running a comparable ESP32 benchmark

The full firmware executes A, B, C and D in order. Enabling
`CONFIG_PQC_ENDURANCE` adds E. Offline firmware and the host and classical
primitive runners provide partial experiments. Use the full Wi-Fi image for a
wireless campaign.

| Stage | Timed workload | Interpretation |
|---|---|---|
| A | Primitive, radio and sensor workload off | Per-operation CPU cost under the benchmark scheduler |
| B | Same primitive with the 1 Hz sensor task running | Concurrent latency and cumulative sensor deadline misses |
| C | Fresh TCP connection, authenticated exchange and protected ACK on associated Wi-Fi | End-to-end session cost. Initial Wi-Fi association is outside the timer. |
| D | Manifest verification and streaming image hashing | Valid and tampered images are separate operations. The radio remains connected in the full profile. |
| E | Repeated fresh sessions, including a deliberately closed connection after the first hello every 100th measured trial, followed by a fresh authenticated exchange | Recovery and reliability under this interruption schedule |

Negative iteration numbers identify warmups. The A and B firmware omits successful
warmups from its timed output. The build event records their count. Each D
valid/tampered decision is checked after stopping its timer. Times represent
the instrumented implementation and include scheduling overhead. PHY/link-layer
byte counts require a separate instrument. Empty CSV cells represent unavailable
measurements.

## Freeze and capture

1. Configure the physical AP and gateway, warmup, repetitions, signing floor and
   endurance choice in `hardware-lab/esp32 configure full`. Build and flash once.
   Pilot admission requires 10 warmups and at least 100 measured iterations per
   primitive per stage per boot. A final plan requires at least 1,000. Endurance
   requires at least 1,000 measured sessions per boot.
2. Copy `experiments/hardware/methodology-pilot.json` to a draft. Fill in the
   SHA-256 from `build/esp32-full/BUILD_INFO.json`, the workload settings and
   approved budgets. Choose `final` for a final campaign. The latency budget
   covers Stage C p95. The energy budget covers the largest measured Stage C
   session in joules. RAM and flash budgets cover the selected build. Preserve
   the ELF, compiler and configuration for subsequent comparisons.
3. Freeze the draft and capture three distinct power cycles. Start the gateway
   before capture. Each invocation below waits for the operator to cycle target
   power with the serial adapter still connected. Opening the serial port or
   pressing EN alone cannot establish an independent physical power cycle.

```sh
python3 scripts/campaign_method.py freeze draft.json frozen.json
hardware-lab/esp32 check-full "$PORT" --plan frozen.json --power-cycle
```

The recorder snapshots the plan and its digest before collecting data. A frozen
output path is created exclusively. A changed plan has a different digest.
Admission checks the ESP32 power-on reset reason as well as the operator's
attestation. Different physical units of the same board model must be kept in
separate campaigns.

## Join, summarize and evaluate

```sh
python3 scripts/campaign_method.py report "$BOOT1" "$BOOT2" "$BOOT3" \
  --plan frozen.json --resources measured-resources.json \
  --output results/processed/campaign/my-configuration
```

The optional resource JSON carries `elf_sha256`, `measurement_source` set to
`hardware`, measured `ram_bytes`, `flash_bytes`, and `provenance` identifying
the measurement report. Free-heap minima alone do not determine total required
RAM. Missing budgets or measurements leave the evaluator unable to award a pass.
Keep the original resource report with the campaign. The evaluator's latency
failure status is `FAIL_DEADLINE`.

The command reads canonical JSONL and manifests and writes joined.csv,
summary.csv, comparison.csv and evaluation.json under the output directory. It joins counters
by run, boot, stage, iteration and operation. The build event supplies the ELF
for that boot. A diagnostic counter stays in counter_ticks. Only a validated
measurement supplies cycles. Algorithm and parameter set distinguish operations
with the same name. For classical comparisons, use board and operation_category
and retain source, algorithm, stage, profile and ELF on both sides. Compare
matching workloads only. The comparison table carries both stage labels and contains no ratios. The historical classical boot lacks a full ELF hash,
and its Stage A workload differs from the historical PQC Stage B workload.

Without a plan, use the same report command without `--plan` and `--resources`.
It produces per-boot exploratory statistics. With a plan, pooling requires three
distinct complete, power-cycled boots with matching ELF, matching frozen plan,
the full sequence, and complete iteration coverage. A failed or interrupted
capture remains part of the experiment. Do not select only successful retries.

Each summary includes measured attempts, timed successes, warmup failures,
median, nearest-rank p95, min and max. Under independent Bernoulli trials the
one-sided exact 95% upper failure bound with zero failures is
`1 - 0.05^(1/n)`, approximately 0.299% at n=1000. Correlation within a boot
or differing fault schedules limit that interpretation.

## Energy and configuration comparisons

Enable the power-marker option and acquire one continuous trace of the entire
boot, beginning and ending with GPIO low. Include warmups. Use
`trace.csv` with columns `time_s,voltage_v,current_a,marker` and digital levels
0 or 1. Put `energy_manifest.json` alongside it with run_id, instrument, boundary,
calibration, sample_rate_hz and dropped_samples. Acquire these as raw inputs
for the run. Preserve the original inputs and store derived tables separately.

The join walks the measured edges in acquisition order, matches each pulse to
the firmware marker sequence and operation identity, and integrates from the
first to last high sample. It rejects missing or extra pulses, overlapping
measurements, sample gaps, nonzero recorded drops and incompatible durations.
The two edge samples bound timing resolution. Separate idle or unrelated traces
need their own acquisition and measurement boundary.

Before comparing flag variants run
`python3 scripts/campaign_method.py check-factor base.sdkconfig variant.sdkconfig --factor CONFIG_PQC_LOW_RAM`.
It compares effective config values and reports changed names. Also hold the
board unit, workload and stage plan, compiler, link conditions and measurement
boundary constant. The study preset changes multiple settings and cannot by
itself establish a one-factor comparison.
