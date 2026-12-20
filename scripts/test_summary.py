"""Print a clear PASS/FAIL summary from a pytest JUnit XML file (used by TEST_HAWA_MODE.bat)."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "reports/test_results.xml")
if not path.exists():
    print(f"No test results found at {path}")
    sys.exit(2)
root = ET.parse(path).getroot()
suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
tot = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
passed = tot["tests"] - tot["failures"] - tot["errors"] - tot["skipped"]
print("=" * 64)
print(f" TESTS RUN : {tot['tests']}")
print(f" PASSED    : {passed}")
print(f" FAILED    : {tot['failures']}")
print(f" ERRORS    : {tot['errors']}")
print(f" SKIPPED   : {tot['skipped']}  (live tests are skipped unless enabled)")
print("=" * 64)
bad = []
for case in root.iter("testcase"):
    if case.find("failure") is not None or case.find("error") is not None:
        bad.append(f"{case.get('classname')}::{case.get('name')}")
for b in bad:
    print(f" FAILED: {b}")
ok = tot["failures"] == 0 and tot["errors"] == 0
print(" OVERALL   : " + ("PASS" if ok else "FAIL"))
print("=" * 64)
sys.exit(0 if ok else 1)
