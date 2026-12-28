# Wireless IEM Adapter

This project takes stereo audio from the headphone jack of an Audient iD4 and sends it over a dedicated 2.4 GHz link to a 3.5 mm receiver. The iD4 keeps its volume control and direct monitoring. The intended load is a pair of THIEAUDIO HYPE 4 MKII earphones.

**The latency target is under 2 ms, measured from the transmitter (TX) input to the loaded receiver (RX) output.** The ten-frame profile carries 16-bit stereo pulse-code modulation (PCM) at 48 kHz. Each packet holds 208 µs of audio. The end-to-end test also has to account for conversion, buffering, clock drift and playback.

No physical measurements yet. The first test uses two bare development boards. The custom PCBs are on hold until those tests pass. Bench work uses dummy loads and a battery simulator only.

## Bench hardware

| Board | Design | Main parts |
|---|---|---|
| Radio | Two [XIAO nRF54L15](https://www.seeedstudio.com/XIAO-nRF54L15-p-6493.html) boards | 101991421, non-Sense, V1.2, no headers |
| Transmitter | [A6 TX](hardware/bench_tx/bench_tx.kicad_pro) | PCM1808, 12.288 MHz oscillator |
| Receiver | [A10 RX](hardware/bench_rx10/bench_rx10.kicad_pro) | PCM5102A, OPA1622, two AQY2C1R6PX switches |

Use the [bench parts list](procurement/A10-review.csv) for this pair. The original receiver in `hardware/bench_rx` has a different voltage divider. The current firmware will read it incorrectly. The root BOM and the boards in `hardware/receiver` and `hardware/transmitter` belong to the earlier wearable study.

## Working on the prototype

- [Build the firmware and run the offline tests](docs/build.md)
- [Check the wiring and plan the first measurements](docs/bench.md)
- [Record test results](testing/P0-record.csv) using the [signal and measurement key](docs/bench.md#signal-and-measurement-key)
- [Component references](datasheets/sources.csv)

## Revision history

The tags `snapshot/A1` through `snapshot/A10` mark the source revisions. The [archive checksums](snapshots.sha256) identify the original packages, which are kept separately.

To inspect the receiver changes, compare the [A9 and A10 revisions](https://github.com/ezrasong/wireless-iem-adapter/compare/bd75b3b458fc7169009c0bd9fa67831ce948db79...7bdbf238ef24228a46b1af5359429e24df251bd4) or run the following from a clone.

```sh
git diff snapshot/A9 snapshot/A10 -- hardware/rev10.py firmware/audio.c firmware/lab.c
```
