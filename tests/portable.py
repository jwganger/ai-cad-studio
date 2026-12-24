"""Identify proprietary dependencies explicitly. All other discovery failures are fatal."""

import sys
import unittest
from pathlib import Path

PRIVATE = (
    "test_workflow.Workflow.",
    "test_capture_pipeline.CapturePipeline.",
    "test_integration.TransportTests.",
    "test_phase3.EvidenceTests.",
    "test_battery_contours.Contours.",
    "test_photo_battery.PhotoBattery.",
    "test_manual_cad.ManualCADTests.test_source_copy_import",
)


def collect(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from collect(item)
        else:
            yield item


sys.path.insert(0, str(Path.cwd()))
path = sys.argv[1]
print(path, flush=True)
suite = unittest.TestSuite()
for test in collect(unittest.defaultTestLoader.discover(path)):
    if test.id().startswith(PRIVATE):
        print("Private fixture required:", test.id(), flush=True)
    else:
        suite.addTest(test)
if not suite.countTestCases():
    if path != "outputs/phase2":
        raise RuntimeError("No portable tests")
else:
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
