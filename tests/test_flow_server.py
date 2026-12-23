from __future__ import annotations

import socket
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from local_flow_server import FlowBridge, LocalFlowServer  # noqa: E402


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class LocalFlowServerTests(unittest.TestCase):
    def test_occupied_preferred_port_is_skipped(self) -> None:
        preferred = find_free_port()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = LocalFlowServer(
                root / "first",
                FlowBridge(root / "first"),
                preferred_port=preferred,
            )
            second = LocalFlowServer(
                root / "second",
                FlowBridge(root / "second"),
                preferred_port=preferred,
            )
            first.start()
            try:
                second.start()
                try:
                    self.assertNotEqual(second.port, first.port)
                    self.assertGreaterEqual(second.port, preferred)
                    self.assertLess(second.port, preferred + 12)
                finally:
                    second.stop()
            finally:
                first.stop()


if __name__ == "__main__":
    unittest.main()
