"""Exercise the E4 GoTo selector and TMC2209 slew/stop paths without moving a mount."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def method(source, signature):
    start = source.index(signature)
    end = source.index("{", start) + 1
    depth = 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


goto = (ROOT / "src/telescope/mount/goto/Goto.cpp").read_text()
driver = (ROOT / "src/lib/axis/motor/stepDir/tmc/tmcStepper/tmc2209/Tmc2209.cpp").read_text()
fixture = """
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
constexpr int STEALTHCHOP = 5, SPREADCYCLE = 4, PS_PARKING = 1, HS_HOMING = 1;
struct { int state; } park, home;
struct Goto {
  float usPerStepBase;
  struct { float usPerStepCurrent; } settings;
  int8_t targetSlewDecayMode() const;
};
struct StepDirTmc2209 {
  bool stealthChopSlewing = false;
  int normalizedDecaySlewing = SPREADCYCLE, applied = OFF, appliedCurrent = 0;
  struct { int value = SPREADCYCLE; } decay;
  int iRun = 1000, iGoto = 2000;
  float iHoldRatio = 0.5;
  void setDecayMode(int mode) { applied = mode; }
  void current(int value, float) { appliedCurrent = value; }
  void modeDecayTracking();
  void modeDecaySlewing();
  void modeDecayGoto(int8_t);
};
"""
fixture += method(goto, "int8_t Goto::targetSlewDecayMode") + "\n"
for name in ("modeDecayTracking", "modeDecaySlewing", "modeDecayGoto"):
    fixture += method(driver, "void StepDirTmc2209::" + name + "(") + "\n"

fixture += """
int main() {
  Goto go{1000000.0F / (38400.0F * 1.125F), {}};
  StepDirTmc2209 driver;
  char base[32], period[32];
  snprintf(base, sizeof(base), "%.3f", go.usPerStepBase);
  const double percentages[] = {25, 49.9, 50, 50.1, 66.7, 100, 150, 200, 50};
  for (double percent : percentages) {
    snprintf(period, sizeof(period), "%.3f", atof(base) * 100 / percent);
    go.settings.usPerStepCurrent = atof(period);
    const int expected = percent <= 50 ? STEALTHCHOP : SPREADCYCLE;
    driver.modeDecayGoto(go.targetSlewDecayMode());
    assert(driver.applied == expected && driver.appliedCurrent == driver.iGoto);
    assert(driver.stealthChopSlewing == (expected == STEALTHCHOP));
    driver.modeDecayTracking();
    assert(!driver.stealthChopSlewing && driver.applied == driver.decay.value);
    assert(driver.appliedCurrent == driver.iRun);
  }
  go.settings.usPerStepCurrent = 2 * go.usPerStepBase;
  assert(go.targetSlewDecayMode() == STEALTHCHOP);
  park.state = PS_PARKING;
  assert(go.targetSlewDecayMode() == OFF);
  park.state = 0;
  home.state = HS_HOMING;
  assert(go.targetSlewDecayMode() == OFF);
  driver.modeDecaySlewing();
  assert(driver.applied == SPREADCYCLE && !driver.stealthChopSlewing);
}
"""

with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "quiet_goto_test"
    subprocess.run(["c++", "-x", "c++", "-std=c++17", "-Wall", "-Werror",
                    "-DON=-2", "-DOFF=-1", "-DGOTO_QUIET_HALF_SPEED=ON",
                    "-o", str(binary), "-"], input=fixture, text=True, check=True)
    subprocess.run([str(binary)], check=True)
print("E4 quiet GoTo presets, 50% boundary, motor currents and mode restoration passed.")
