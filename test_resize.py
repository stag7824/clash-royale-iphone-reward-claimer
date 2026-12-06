import json
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
claimer = runpy.run_path(str(ROOT / "claim-rewards.py"))
rules = json.loads((ROOT / "reward-screens.json").read_text())


class ResizeTest(unittest.TestCase):
    def test_recognize_and_tap_scrolled_free_claim(self):
        rule = next(r for r in rules if r["name"] == "Free Pass lane claim")
        # Width, height, backing scale, and phone display bounds in capture pixels.
        for width, height, scale, left, top, right, bottom in (
            (544, 1202, 2, 16, 76, 528, 1186),
            (1032, 2258, 2, 16, 76, 1016, 2242),
            (516, 1129, 1, 8, 38, 508, 1121),
        ):
            with self.subTest(width=width, height=height):
                def to_pixel(x, y):
                    return (round(left + (x - 16) * (right - left) / 512),
                            round(top + (y - 76) * (bottom - top) / 1110))

                stride = width * 4 + 16
                data = bytearray(stride * height)
                cols, rows = claimer["sample_offsets"](width, height, stride, width / scale, height / scale)
                frame = data, cols, rows
                self.assertIsNone(claimer["find_control"](frame, [rule]))
                button_y = 780
                patterns = [(p, 0) for p in rule["patterns"]]
                patterns.append((rule["movingButton"]["pattern"], button_y - rule["tap"][1]))
                for pattern, dy in patterns:
                    for x, y, red, green, blue in pattern["points"]:
                        px, py = to_pixel(x, y + dy)
                        i = py * stride + 4 * px
                        data[i:i+3] = bytes((blue, green, red))
                selected, (x, y) = claimer["find_control"](frame, [rule])
                self.assertIs(selected, rule)
                self.assertEqual(x, rule["tap"][0])
                self.assertAlmostEqual(y, button_y, delta=3)
                window = {"kCGWindowNumber": 1, "kCGWindowBounds": {
                    "X": 101, "Y": 73, "Width": width / scale, "Height": height / scale}}
                click = claimer["click"]
                px, py = to_pixel(x, y)
                kit, quartz = Mock(), Mock()
                kit.NSWindow.windowNumberAtPoint_belowWindowWithWindowNumber_.return_value = 1
                quartz.CGDisplayBounds.return_value.size.height = 1440
                with patch.dict(click.__globals__, mirror=lambda: window, AppKit=kit, q=quartz), patch("time.sleep"):
                    self.assertIsNone(click(window, (x, y)))
                    self.assertEqual(quartz.CGEventPost.call_count, 2)
                    for call in quartz.CGEventCreateMouseEvent.call_args_list:
                        tap_x, tap_y = call.args[2]
                        self.assertAlmostEqual(tap_x, 101 + px / scale, delta=0.5)
                        self.assertAlmostEqual(tap_y, 73 + py / scale, delta=0.5)
