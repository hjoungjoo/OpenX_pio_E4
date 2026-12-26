# Building OnStepX with PlatformIO

This project keeps the original Arduino sketch layout and uses `platformio.ini`
to tell PlatformIO which files to build.

## Environment

Default environment:

```text
onstepx_esp32_mf_oozoo_e4
```

Current target:

- ESP32 Dev Module compatible board
- `MF_OOZOO_E4` pinmap from `Config.h`
- `huge_app.csv` partition layout
- `TMCStepper` library
- serial monitor and firmware USB command port at `230400` (10.28z onward)
- PlatformIO `platformio/espressif32@6.7.0` with Arduino-ESP32 `2.0.16`

`platformio_deps.cpp` exists only to help PlatformIO's Library Dependency Finder
see the ESP32 built-in libraries used through OnStepX headers.

## VS Code

Install the PlatformIO IDE extension, then open this folder. PlatformIO should
detect `platformio.ini` automatically.

Useful commands:

```text
PlatformIO: Build
PlatformIO: Upload
PlatformIO: Monitor
PlatformIO: Clean
```

The workspace also has VS Code tasks that call `tools/pio.ps1`, so
`Ctrl+Shift+B` runs a PlatformIO build even if `pio.exe` is not on `PATH`.

## Upload Port

PlatformIO usually auto-detects the ESP32 serial port. If it does not, add this
to the environment in `platformio.ini`:

```ini
upload_port = COM5
monitor_port = COM5
```

Replace `COM5` with the port shown by PlatformIO or Windows Device Manager.

## Debug

Software serial monitoring works over USB. True breakpoints require an ESP32
JTAG debugger such as ESP-Prog. After wiring the debugger, uncomment the
`debug_tool` lines in `platformio.ini`.

## E4 GoTo speed

In 10.29h the E4 base speed is 1.125°/s. The default 200% gives 2.25°/s,
the same speed as 150% on 10.29f and 10.29g. The controller stores the
step period, so a saved speed within the new range keeps its physical
value. Faster settings are capped at 2.25°/s. Hardware limits still apply.

| GoTo setting | Speed (°/s) |
| --- | ---: |
| 25% | 0.28125 |
| 50% | 0.5625 |
| 100% | 1.125 |
| 150% | 1.6875 |
| 200% | 2.25 |

To save 200%, select it in INDI while idle or send `:SX93,1#` over an
exclusive serial connection. Check `:GX97#` for 2.250 and `:GX92#` for
half the base period reported by `:GX93#`. At 38,400 steps/degree these
periods are 11.574 and 23.148 µs. Use `:ERESET#` for a controlled reboot.

The startup rate test covers first use, saved selections, invalid data,
controller limits, and builds with rate memory or GoTo disabled.

## Host regression checks

With Python 3 and a host C++17 compiler installed:

```sh
bash tools/test_commands.sh
python3 tests/host/tracking_pulse_test.py
python3 tests/host/stepdir_transition_test.py
python3 tests/host/upstream_safety_test.py
python3 tests/host/home_reset_test.py
python3 tests/host/goto_startup_rate_test.py
python3 tests/host/upstream_202611_test.py
```

The pulse test extracts the current firmware's tracking, guide and coordinate
functions, substitutes a deterministic clock and hardware stubs, and checks
240 timing cases across Alt/Az, Alt/Alt and equatorial mounts. It also checks
overlapping axes, guide changes during a periodic calculation, reversal and
abort. It also checks 800 trajectory derivatives across both non-equatorial
mount types, five compensation modes, directions and tracking offsets. The
refraction and pointing corrections in this fixture are synthetic; they expose
asymmetric endpoint handling without claiming real atmospheric accuracy.
Input changes across yields and non-finite rate rejection are covered as well.
All six tests enable AddressSanitizer and UndefinedBehaviorSanitizer.

The step/dir transition test compiles the current frequency and mode-switch
functions and checks requested rates across microstep ratios, acceleration,
deceleration, repeated rates, stop/restart and backlash. It covers PULSE,
SQUARE and DEDGE waveforms, including the regression where a new tracking
rate numerically equals the previous coarse-microstep pulse rate. ISR boundary
arrival and hardware are stubbed; it does not measure vibration or step loss.

The upstream safety test compiles the actual NV volume and CRC implementation
with an in-memory device. It checks repeated reset requests, durable flushes,
I/O failures, timeouts and cancelled MCU resets. It also covers numeric/model
coefficient validation, alignment round trips and fallback, pole orientation,
runtime Sync settings (including failed-save preservation), and home/park abort.
The home reset test compiles the current reset function with simulated motor
counters, absolute sources and coordinate limits. It checks reference preservation,
startup initialization, rejection before either axis is changed, authoritative
homing, busy motion and failed counter resets across ordinary, wrapping, sector
and tangent-arm configurations.
No physical device is accessed by these host tests.

The November integration test covers pulse/manual guide transitions and GoTo
stop completion, raw LX200 ACK and live mount geometry, below-horizon
refraction, and the upstream WiFi sleep override. Brake control is compiled
with the feature disabled, with one release output, and with separate release
and hold outputs; startup failures, motor faults and explicit disables are
tested using simulated GPIOs and time. These fixtures do not validate a real
brake circuit or the UNO R4 hardware timers.

In a ptrace-based sandbox, use `ASAN_OPTIONS=detect_leaks=0` if LeakSanitizer
cannot enumerate threads. This does not replace a device output timing test.
