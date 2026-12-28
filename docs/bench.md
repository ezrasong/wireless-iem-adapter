# Bench notes

The first test uses two bare XIAO boards, one at a time. It checks boot and safe shutdown before spending money on the audio boards. No tests have been run on physical hardware.

The [test record](../testing/P0-record.csv) uses TX for the transmitter and RX for the receiver. The first rows cover debug access and radio frequency (RF) tests. The [signal and measurement key](#signal-and-measurement-key) maps the later rows to the schematic.

## Before power

Check the SKU and **V1.2** marking on both boards. Seeed changed the rear debug pad assignments in the [V1.2 revision](https://files.seeedstudio.com/wiki/XIAO_nRF54L15/PCN-101991421%20Seeed%20Studio%20XIAO%20nRF54L15%20V1.2.pdf). The [wiring table](../mechanical/bench/A9-harness.csv) and [pad coordinates](../mechanical/bench/seeed-v12.json) are derived from [Seeed Studio's V1.2 design](https://files.seeedstudio.com/wiki/XIAO_nRF54L15/res/202004629_XIAO_nRF54L15_V1.2_SCH_%26PCB_260605.zip) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Verify actual population and orientation.

**Do not use a default OpenOCD attach to identify a board.** The [upstream script](https://github.com/zephyrproject-rtos/zephyr/blob/475e36234317f55d8366e2942d2480e5bebf1ac1/boards/seeed/common/openocd_nrf54l.cfg#L172-L191) can erase a locked device after an examination failure. The local configuration is a review template. Confirm factory behavior, recovery, debug policy and ownership of the boot region before any connection. Stop on a lock or an unexpected target. Power, programming, RF tests and fabrication require separate approval.

## Bare boards

1. With the audio cards disconnected, tie D0 to ground through 10 kΩ. Start under reset with a current-limited 5.00 V USB fixture at 50 mA. Stop on foldback, heat or unexplained current. Check the 3.3 V rail stays between 3.20 and 3.40 V. Review branch loads before considering a higher limit, capped at 150 mA for this test.
2. With the approved local RX build, check cold boot, clock, watchdog and undervoltage detection. The receiver should enter FAULT with all enables low even with the key held. Remove the resistor with power off. Repeat on the other board.
3. Only in an approved RF fixture, evaluate the bare probe pair. Run ten distinct trials each at 10, 8 and 12 frames. Keep every attempt with its run ID, firmware hashes and independent RF capture.

Each board produces a 96,076-byte report per trial. Use [probe.py](../testing/probe.py) for a pair and [series8.py](../testing/series8.py) for a batch. Check each trial against all three criteria.

- Cover every hop, receive the first sequence number at or below 256 and lose no subsequent packets.
- Record no cyclic redundancy check (CRC) errors or relocks.
- Keep interval error at or below 4 µs and relative clock error within ±42 parts per million (ppm).

The two timers have different origins. Their difference cannot give input-to-output latency.

## Audio cards

Use the A6 TX and A10 RX only after the bare boards pass and the assembly has been reviewed. Check connector fit, polarity, wiring and the [screened component limits](../testing/P0-record.csv). Leave the receiver's K1 and K2 switches off the board for initial checks. Use two independent, noninductive 18 Ω loads rated at least 1 W each. No battery or earphones.

J4 pin 1 is square. With J2 at the bottom, odd pins run left to right on the lower row. Solder short insulated wires directly. Pair each clock and data line with a return. Aim for 30 mm or less on these signals. Keep the XIAO antenna past the edge of the audio card, with leads and metal clear of the antenna. Verify in the assembled fixture.

- **TX.** Feed J1 and the XIAO from separate branches of the same switched 5 V source. Keep the iD4 muted initially.
- **RX.** Establish ground with power off. Bring up the XIAO first. With V33 valid and the amplifier inhibited, ramp J3 pin 1 to 3.80 V at ≤0.1 V/ms from a simulator limited to 10 mA. J3 pin 2 is return. At 3.80 V on TP10, expect about 226 mV on D0 and 2059 raw ADC counts. The A10 divider is 158 kΩ over 10 kΩ with gain 2.
- **Startup.** Check the simulator response into a separate pulse load first. Nominal VA capacitance is 37.4 µF. Charging it to 3.135 V in 750 µs would average 156 mA before other loads. The proposed 100 mA active test limit may intervene. Stop on compliance or repeated starts and review the trace. Never increase the limit to force startup.
- **Shutdown.** XSMT falls first. The firmware waits four ticks before disabling the amp, then one more before removing analogue power. Hard faults bypass the delay. Check both contacts electrically after fitting them. LINK only reports latch state. Require isolation within 500 µs of CLEAR going low and less than 2 mV DC at each load. Verify VA and NEG have discharged, ramp the simulator off and wait for TP10 below 0.10 V before removing V33.

Record transitions with [power10.py](../testing/power10.py) and [guard_capture.py](../testing/guard_capture.py). Review overshoot, ringing and output energy separately. Stop on any unexpected reclosure, backfeed or rail excursion.

## Analogue latency

Check the iD4 generation and actual source level first. Use the front headphone output with direct monitoring retained. Measure the waveform at the TX jack and across the RX load on the same clock. Calibrate channel skew with a split signal, then test left, right and both together. Keep at least 1,000 events per condition. Report the median, 95th percentile (p95), 99th percentile (p99) and worst latency. Aim for less than 2 ms and reject excursions over 5 ms.

Use the [run log](../testing/runs.csv) to record input level, load, clocks, instrument uncertainty, firmware and raw captures. Repeat the separation test with each channel driven alone. A shared sleeve can dominate crosstalk at 18 Ω.

## Signal and measurement key

| Label | What to look for |
|---|---|
| SWD | Serial Wire Debug, the interface on the rear debug pads. Review the [access warning](#before-power) before connecting a probe. |
| TRS | Tip, ring and sleeve contacts of the 3.5 mm stereo plug. |
| ADC, DAC | Analogue-to-digital and digital-to-analogue converters. The D0 reading comes from the receiver's voltage-sensing ADC. |
| V33, VA, NEG | The 3.3 V logic supply, positive analogue supply and negative analogue supply, respectively. |
| SIM, BAT, TP10 | The simulator feeds SIM at J3. BAT is the downstream node after U14, measured at test point TP10. Use a simulator only. |
| NREF | Reference voltage from R51 and R52 at U11 pin 5 for monitoring the negative rail. |
| PRELEFT, PRERIGHT | Left and right outputs before the isolation switches. |
| XSMT, AMP_LOCAL, AUDIO_EN | DAC soft mute (low mutes), local amplifier enable and analogue supply enable. |
| CLEAR, CLR_FAST, LINK | CLEAR is the protection signal. U12 drives CLR_FAST at the U9 latch clear input. LINK reports the latch state. Measure switch isolation separately. |
| SCKI, BCLK, LRCLK, SD | System clock input on the TX converter (MCLK net), bit clock, left/right frame clock and serial audio data. |
| HFXO, PHY, PLL | High-frequency crystal oscillator, radio physical layer and phase-locked loop. |
| THD+N, µV RMS | Total harmonic distortion plus noise, and root-mean-square voltage in microvolts. |
