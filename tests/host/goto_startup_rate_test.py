"""Compile the real GoTo startup calculation with E4 parameters and a mock NV store."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / "src/telescope/mount/goto/Goto.cpp").read_text()
header = (ROOT / "src/telescope/mount/goto/Goto.h").read_text()
config = (ROOT / "Config.h").read_text()


def value(name):
    return re.search(rf"^#define {name}\s+(\S+)", config, re.MULTILINE)[1]


assert value("SLEW_RATE_DEFAULT_PERCENT") == "200"
assert value("SLEW_RATE_MEMORY") == "ON"
assert value("SLEW_RATE_BASE_DESIRED") == "1.125"
start = source.index("void Goto::initSlewRate()")
end = source.index("\n}", start) + 2
slowest = re.search(r"float slowestSlewPeriod\(\) const .*", header)[0]
fixture = f"""
#include <algorithm>
#include <cassert>
#include <cmath>
using std::isfinite;
#define ON -2
#define OFF -1
#define RAD_DEG_RATIO 57.295779513
#define SLEW_RATE_BASE_DESIRED {value("SLEW_RATE_BASE_DESIRED")}
#define SLEW_RATE_DEFAULT_PERCENT {value("SLEW_RATE_DEFAULT_PERCENT")}
#define constrain(x,a,b) std::clamp((x),(a),(b))
struct {{ double getStepsPerMeasure() {{return {value("AXIS1_STEPS_PER_DEGREE")} * RAD_DEG_RATIO;}} }} axis1;
struct Settings {{ float usPerStepCurrent; }};
struct NV {{
  int writes = 0;
  NV& kv() {{ return *this; }}
  void put(int, Settings s) {{ assert(isfinite(s.usPerStepCurrent)); ++writes; }}
}} store;
NV& nv() {{ return store; }}
struct Goto {{
  float usPerStepBase, minimum = 1.5625F;
  int nvKey = 0;
  Settings settings;
  void initSlewRate();
  float usPerStepLowerLimit() {{ return minimum; }}
  {slowest}
}};
{source[start:end]}
"""
fixture += """
int main() {
  Goto go;
  [[maybe_unused]] const float base = 1000000.0F / (38400 * 1.125F);
  auto check = [&](float stored, float expected, int writes) {
    store.writes = 0;
    go.settings.usPerStepCurrent = stored;
    go.initSlewRate();
    assert(fabs(go.settings.usPerStepCurrent - expected) < 0.0001F);
    assert(store.writes == writes);
  };
#if GOTO_FEATURE == OFF
  check(1000001, 1000000.0F/38400, 0);
#elif SLEW_RATE_MEMORY == OFF
  check(base/1.5F, base/2, 0);
#else
  check(1000001, base/2, 1);
  check(go.settings.usPerStepCurrent, base/2, 0);
  // 10.29g stored periods, in microseconds. Both must boot at the same
  // speed as the original 150% setting, including the faster old 200%.
  check(1000000.0F / (38400 * 2.25F), base/2, 0);
  check(1000000.0F / (38400 * 3.0F), base/2, 0);
  assert(fabs(1000000.0F / (38400 * go.settings.usPerStepCurrent) - 2.25F) < 1e-5F);
  assert(fabs(go.usPerStepBase / go.settings.usPerStepCurrent - 2.0F) < 1e-5F);
  for (float percent : {25, 50, 100, 150, 200}) {
    const float period = base*100/percent;
    check(period, period, 0);
  }
  check(0, base, 1);
  check(NAN, base, 1);
  check(INFINITY, base, 1);
  check(-1, base, 1);
  check(0.1F, base/2, 0);
  check(999, 4*base, 0);
  go.minimum = 12;
  check(1000001, 12, 1);
  check(base/2, 12, 0);
#endif
}
"""

with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "goto_startup_rate"
    for feature, memory in [("ON", "ON"), ("ON", "OFF"), ("OFF", "ON")]:
        subprocess.run(["c++", "-x", "c++", "-std=c++17", "-Wall", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        f"-DGOTO_FEATURE={feature}", f"-DSLEW_RATE_MEMORY={memory}",
                        "-o", str(binary), "-"], input=fixture, text=True, check=True)
        subprocess.run([str(binary)], check=True)
print("GoTo startup rate, saved overrides, limits and disabled features passed.")
