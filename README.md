# NUCLEO Ethernet Telemetry (Zephyr)

A small, complete measurement chain: **sensor → ADC → Zephyr firmware → Ethernet/UDP → Python analysis**,
with a two-way command channel. Built on an STM32 NUCLEO-F767ZI and an Ubuntu laptop connected by a direct
Ethernet cable.

The board measures its own die temperature, oversamples it, and streams it at a fixed rate. The laptop
logs, plots live, fits models, and can change the board's rate and averaging on the fly.

![Finger test](docs/finger_test.png)

## Architecture

```
NUCLEO-F767ZI (Zephyr RTOS)                         Laptop (Ubuntu, Python)
 ├─ main thread: die-temp ADC, N-sample average      ├─ live.py  live plot + CSV log
 │   └─ UDP telemetry → 192.168.50.1:5005  ───────►  ├─ rx.py    logger + loss/jitter check
 └─ cmd thread: UDP 5006  ◄──── rate / avg / status ─ ├─ cmd.py   command shell
                                                      └─ fit.py   exponential fits
 192.168.50.2  ◄────────── direct Ethernet ─────────► 192.168.50.1 (enp0s31f6)
```

Telemetry line (one UDP datagram): `seq=123 t_ms=12345 temp_c=34.182 n=64`

Commands (UDP port 5006, text, one reply per command):

| Command | Effect |
|---|---|
| `rate <1-100>` | telemetry rate in Hz |
| `avg <1-256>` | ADC readings averaged per packet |
| `status` | period, averaging, overrun count, uptime |
| `help` | list commands |

## Results

**Link.** 0 packets lost in every run (up to ~1000 packets per run). At 10 Hz, the arrival interval on the
laptop was 100.00 ms mean with 0.11-0.27 ms standard deviation (board timer + Ethernet + Linux scheduling).
Telemetry uses absolute-time sleeps (`K_TIMEOUT_ABS_MS`), so timing errors do not accumulate.

**Startup.** The first version lost ~21 packets after every reset because it sent before the Ethernet link had
finished negotiating. The firmware now waits for carrier before streaming; after reset the stream restarts at
`seq=0` with no loss (~2.2 s from reset to first packet).

**Oversampling.** A single reading is quantised to one ADC LSB ≈ 0.32 °C (0.81 mV / 2.5 mV/°C).
Averaging 64 readings gives a noise floor of ~0.035 °C sd, the √64 ≈ 8× improvement expected when noise
dithers the input across codes. (Resolution, not accuracy: the sensor's absolute accuracy is ~±1-2 °C.)

**Thermal time constant.** Heating the package with a finger and fitting the cool-down:

| Model | τ | Residual sd |
|---|---|---|
| 1 exponential | **12.9 ± 0.3 s** | 36 mC |
| 2 exponentials | 4.9 ± 3.7 s / 15 ± 3 s | 36 mC |

The single exponential already reaches the 35 mC noise floor; the second term adds no information
(its parameters are unconstrained), so the simpler model is kept.

![Cooling fit](docs/cooling_fit.png)

**Firmware timing budget.** At 100 Hz (10 ms per cycle), the overrun counter shows how many readings fit:

| avg | overruns/s | |
|---|---|---|
| 46 | 0 | fits |
| 50 | ~10 | marginal: 1 cycle in 10 misses |
| 54 | ~83 | most cycles miss |
| 256 | every cycle | real rate 19.5 Hz → ~0.20 ms per reading |

Each `sensor_sample_fetch()` costs ~0.2 ms, about 10× the ADC hardware conversion time. The overhead is in
the driver path (single conversion per call). The edge is soft because network-thread and interrupt activity
varies from cycle to cycle, so a real budget should keep 10-20 % margin (avg ≤ ~44 at 100 Hz).

## Quick start

Laptop network (once):
```bash
nmcli con add type ethernet ifname enp0s31f6 con-name nucleo-lan \
  ipv4.method manual ipv4.addresses 192.168.50.1/24 ipv4.never-default yes ipv6.method disabled
nmcli con up nucleo-lan
```

Firmware (Zephyr workspace with west):
```bash
west build -p always -b nucleo_f767zi path/to/this/repo -d build
west flash -d build
```

Laptop tools:
```bash
pip install -r requirements.txt
python3 live.py            # live plot + CSV log
python3 cmd.py             # interactive commands (second terminal)
python3 fit.py log.csv 53  # fit a cool-down starting at t=53 s
```

## Files

| File | Purpose |
|---|---|
| `src/main.c` | telemetry + command threads |
| `prj.conf`, `app.overlay` | networking config, ADC and die-temp sensor enabled |
| `live.py`, `rx.py` | receivers (live plot / logger with loss and jitter statistics) |
| `cmd.py` | command shell |
| `plot.py`, `fit.py` | plotting and exponential fits with uncertainties |
| `docs/` | example data and figures |

## Next steps

- Continuous ADC scan with DMA instead of per-call `sensor_sample_fetch()` (target ~10× faster per reading)
- Second telemetry node (ESP32 over Wi-Fi) in the same live plot
- Binary telemetry format and a sequence-number-based loss counter on the board side
