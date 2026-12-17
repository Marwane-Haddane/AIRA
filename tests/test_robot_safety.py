"""Robot safety regression checks. All serial I/O is mocked; no hardware is opened."""

import json
import struct
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch

import dobot_service as service


def job():
    return {
        "strokes": [[{"x": -0.5, "y": -0.5}, {"x": 0.5, "y": 0.5}]],
        "settings": {"centerX": 210, "centerY": 0, "paperSize": 130,
                     "penUpZ": 14, "penDownZ": 0, "speed": 10},
        "validated": True, "confirmed": True,
        "checks": dict.fromkeys(("workspace", "pen", "clearance", "operator"), True),
    }


class RobotSafetyTests(unittest.TestCase):
    def setUp(self):
        self.link = service.DobotLink()
        self.link.port = Mock()

    def approve(self, payload):
        payload["validationToken"] = self.link.validate_job(payload)["validationToken"]

    def test_validation_is_read_only_and_works_disconnected(self):
        self.link.port = None
        with patch.object(self.link, "_request") as request:
            self.assertTrue(self.link.validate_job(job())["validationToken"])
            request.assert_not_called()

    def test_old_boolean_approval_cannot_start_motion(self):
        with self.assertRaisesRegex(service.DobotProtocolError, "exact drawing"):
            self.link.start_draw(job())

    def test_every_setting_and_path_is_bound_to_receipt(self):
        changes = {"centerX": 211, "centerY": 1, "paperSize": 131,
                   "penUpZ": 15, "penDownZ": 1, "speed": 11}
        for key, value in changes.items():
            with self.subTest(key=key):
                payload = job()
                self.approve(payload)
                payload["settings"][key] = value
                with self.assertRaisesRegex(service.DobotProtocolError, "exact drawing"):
                    self.link.start_draw(payload)
        payload = job()
        self.approve(payload)
        payload["strokes"][0][0]["x"] += 0.01
        with self.assertRaisesRegex(service.DobotProtocolError, "exact drawing"):
            self.link.start_draw(payload)

    def test_receipt_is_single_use_and_worker_gets_copies(self):
        payload = job()
        self.approve(payload)
        with patch.object(service.threading, "Thread") as thread:
            thread.return_value.is_alive.return_value = False
            self.link.start_draw(payload)
            mapped, settings = thread.call_args.kwargs["args"]
            self.assertEqual(mapped, [[(242.5, 32.5), (177.5, -32.5)]])
            with self.assertRaises(service.DobotProtocolError):
                self.link.start_draw(payload)
            payload["settings"]["penUpZ"] = 39
            payload["strokes"][0][0]["x"] = 0
            self.assertEqual(settings["penUpZ"], 14)
            self.assertEqual(mapped[0][0], (242.5, 32.5))
            with self.assertRaises(service.DobotProtocolError):
                self.link.start_draw(payload)

    def test_receipt_expires_and_cannot_cross_service_instances(self):
        payload = job()
        with patch.object(service.time, "monotonic", return_value=100):
            self.approve(payload)
        with patch.object(service.time, "monotonic", return_value=100 + service.VALIDATION_TTL_SECONDS):
            with self.assertRaises(service.DobotProtocolError):
                self.link.start_draw(payload)
        other = service.DobotLink()
        other.port = Mock()
        with self.assertRaises(service.DobotProtocolError):
            other.start_draw(payload)

    def test_invalid_jobs_are_rejected(self):
        invalid = []
        for up, down in ((2, 10), (5, 5), (41, 0), (14, -6)):
            payload = job()
            payload["settings"].update(penUpZ=up, penDownZ=down)
            invalid.append(payload)
        for key in job()["settings"]:
            for value in (float("nan"), float("inf"), None, "", True):
                payload = job()
                payload["settings"][key] = value
                invalid.append(payload)
        for strokes in ([], None, {}, [[{"x": 0, "y": 0}]], job()["strokes"] * 151,
                        [[{"x": 0, "y": 0}] * 12001],
                        [[{"x": 0.84, "y": 0}, {"x": 0, "y": 0}]],
                        [[{"x": float("nan"), "y": 0}, {"x": 0, "y": 0}]],
                        [[{"x": True, "y": 0}, {"x": 0, "y": 0}]]):
            payload = job()
            payload["strokes"] = strokes
            invalid.append(payload)
        for key, value in (("centerX", 79), ("centerY", 121), ("paperSize", 141), ("speed", 31)):
            payload = job()
            payload["settings"][key] = value
            invalid.append(payload)
        unreachable = job()
        unreachable["settings"].update(centerX=300, centerY=120)
        invalid.append(unreachable)
        for index, payload in enumerate(invalid):
            with self.subTest(index=index), self.assertRaises(service.DobotProtocolError):
                self.link.validate_job(payload)

    def test_missing_confirmation_or_any_physical_check_is_rejected(self):
        for key in ("confirmed", "validated", "workspace", "pen", "clearance", "operator"):
            payload = job()
            self.approve(payload)
            if key in payload:
                payload[key] = False
            else:
                payload["checks"][key] = False
            with self.subTest(key=key), self.assertRaises(service.DobotProtocolError):
                self.link.start_draw(payload)

    def test_disconnected_and_busy_jobs_are_rejected(self):
        payload = job()
        self.approve(payload)
        self.link.port = None
        with self.assertRaisesRegex(service.DobotProtocolError, "Connect"):
            self.link.start_draw(payload)
        self.link.port = Mock()
        self.link.job_thread = Mock()
        self.link.job_thread.is_alive.return_value = True
        with self.assertRaisesRegex(service.DobotProtocolError, "already running"):
            self.link.start_draw(payload)

    def test_stop_revokes_receipts_and_disconnect_stops_before_close(self):
        payload = job()
        self.approve(payload)
        events = []
        self.link.port.close.side_effect = lambda: events.append("close")
        with patch.object(self.link, "_request", side_effect=lambda *a, **k: events.append(a[0])):
            self.link.disconnect()
        self.assertEqual(events, [242, "close"])
        self.assertTrue(self.link.cancel_event.is_set())
        self.assertIsNone(self.link.port)
        self.assertFalse(self.link.validations)
        self.assertEqual(self.link.job["state"], "stopped")

    def test_cancel_before_worker_initialization_never_starts_queue(self):
        self.link.cancel_event.set()
        mapped, settings, _ = self.link._prepare_job(job())
        with patch.object(self.link, "_get_pose", return_value={"x": 210, "y": 0, "z": 0, "r": 0}), \
                patch.object(self.link, "_request") as request:
            self.link._draw_worker(mapped, settings)
        self.assertEqual([call.args[0] for call in request.call_args_list], [242])
        self.assertEqual(self.link.job["state"], "stopped")

    def test_connect_only_reads_pose(self):
        self.link.port = None
        fake_serial = Mock()
        fake_serial.Serial.return_value = Mock()
        with patch.object(service, "serial", fake_serial), \
                patch.object(service.time, "sleep"), \
                patch.object(self.link, "_request", return_value=struct.pack("<8f", *([0] * 8))) as request:
            self.link.connect("SIMULATED")
        self.assertEqual([call.args[0] for call in request.call_args_list], [10])

    def test_worker_raises_at_current_xy_before_travel_and_finishes_pen_up(self):
        mapped, settings, _ = self.link._prepare_job(job())
        motions = []

        def request(command, **kwargs):
            if command == 84:
                motions.append(struct.unpack("<B4f", kwargs["params"]))
                return struct.pack("<Q", len(motions))
            return b""

        with patch.object(self.link, "_get_pose", return_value={"x": 200, "y": 10, "z": 0, "r": 0}), \
                patch.object(self.link, "_request", side_effect=request), \
                patch.object(self.link, "_wait_for_index"):
            self.link._draw_worker(mapped, settings)
        self.assertEqual(motions[0][1:4], (200, 10, 14))
        self.assertEqual(motions[1][1:4], (242.5, 32.5, 14))
        self.assertEqual(motions[2][3], 0)
        self.assertEqual(motions[-1][3], 14)
        self.assertEqual(self.link.job["state"], "complete")

    def test_mid_job_stop_queues_no_further_movement(self):
        mapped, settings, _ = self.link._prepare_job(job())
        commands = []

        def request(command, **kwargs):
            commands.append(command)
            if command == 84:
                self.link.stop_job()
                return struct.pack("<Q", 1)
            return b""

        with patch.object(self.link, "_get_pose", return_value={"x": 210, "y": 0, "z": 0, "r": 0}), \
                patch.object(self.link, "_request", side_effect=request):
            self.link._draw_worker(mapped, settings)
        self.assertEqual(commands.count(84), 1)
        self.assertEqual(self.link.job["state"], "stopped")


class HttpSafetyTests(unittest.TestCase):
    def test_validation_and_errors_over_http_without_hardware(self):
        link = service.DobotLink()
        with patch.object(service, "LINK", link), patch.object(service.RoboGeniusHandler, "log_message"):
            server = ThreadingHTTPServer(("127.0.0.1", 0), service.RoboGeniusHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = HTTPConnection(*server.server_address, timeout=3)
            try:
                def post(route, payload):
                    connection.request("POST", route, json.dumps(payload), {"Content-Type": "application/json"})
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())

                status, receipt = post("/api/validate", job())
                self.assertEqual(status, 200)
                self.assertTrue(receipt["validationToken"])
                payload = job()
                payload["settings"]["penUpZ"] = 2
                payload["settings"]["penDownZ"] = 10
                status, error = post("/api/validate", payload)
                self.assertEqual(status, 400)
                self.assertIn("above", error["error"])
                status, error = post("/api/validate", [])
                self.assertEqual(status, 400)
                self.assertIn("JSON object", error["error"])
                status, _ = post("/api/draw", job())
                self.assertEqual(status, 400)
                self.assertIsNone(link.port)
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
