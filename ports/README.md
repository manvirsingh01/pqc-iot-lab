# Additional device ports

These source integrations are not hardware-validated ports. Keep original ESP32 artifacts unchanged.

Zephyr: activate a pinned SDK workspace, then `west build -b nrf52840dk/nrf52840 ports/zephyr`. The initial 24 KiB main stack uses the upstream low-RAM backend. Measure actual stack use before reducing it or admitting a smaller board. Boards without a supported CSPRNG must fail configuration; do not substitute Arduino random(). The timer uses kernel ticks converted to microseconds, not measured CPU cycles. The default environment is unclassified. Set -DPQC_ENVIRONMENT=hardware for physical boards or simulation for emulator runs; it is never inferred from compilation.

Pico: set PICO_SDK_PATH and configure `cmake -S ports/pico -B build/pico -DPICO_BOARD=pico2 -DPQC_ENTROPY_SOURCE=/absolute/reviewed_rng.c`. The entropy source must implement randombytes and return an error if entropy fails. The build intentionally refuses to guess an RP2040 secure entropy path. Review stack reservation in the Pico linker/startup configuration before execution. The initial serial self-test has no wireless adapter.

Both reuse the pinned portable crypto and public fixtures. Add -DPQC_BENCH_SIGNING=ON to include ML-DSA keygen/signing smoke tests; validate the added static buffers and stack requirements before device execution. The shared harness has passed host compilation/execution in both modes using python3 scripts/check_port_selftest.py; this is not an SDK build. SDK revisions and hardware evidence must be frozen before campaign admission. Neither port establishes device feasibility or implements OTA activation.
