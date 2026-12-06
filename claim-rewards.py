#!/usr/bin/python3
"""Claim visible Clash Royale rewards through iPhone Mirroring on macOS."""
import argparse
import json
import sys
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import AppKit
import Quartz as q

WIDTH, HEIGHT = 544, 1202
RULES = Path(__file__).with_name("reward-screens.json")


def phone_axis(value, reference, window_points, before, after):
    # The reference capture is Retina (2 pixels per Mac point). The toolbar
    # and bezel stay the same size in Mac points when the phone is enlarged.
    return before + (value / 2 - before) * (window_points - before - after) / (
        reference / 2 - before - after)


@lru_cache(maxsize=4)
def sample_offsets(width, height, stride, window_width, window_height):
    def indices(reference, pixels, points, before, after):
        result = []
        for i in range(reference):
            position = phone_axis(i, reference, points, before, after)
            result.append(min(pixels - 1, max(0, round(position * pixels / points))))
        return result
    columns = indices(WIDTH, width, window_width, 8, 8)
    rows = indices(HEIGHT, height, window_height, 38, 8)
    return [4 * x for x in columns], [stride * y for y in rows]


def windows(include_offscreen=False):
    option = q.kCGWindowListOptionAll if include_offscreen else q.kCGWindowListOptionOnScreenOnly
    return q.CGWindowListCopyWindowInfo(option, 0)


def mirror(include_offscreen=False):
    for w in windows(include_offscreen):
        bounds = w["kCGWindowBounds"]
        if (w.get("kCGWindowOwnerName") == "iPhone Mirroring" and w.get("kCGWindowLayer") == 0
                and bounds["Height"] > 1.5 * bounds["Width"] and bounds["Width"] > 16):
            return w
    sys.exit("Open iPhone Mirroring and its Clash Royale reward screen, then run again.")


def capture(w):
    image = q.CGWindowListCreateImage(
        q.CGRectNull, q.kCGWindowListOptionIncludingWindow, w["kCGWindowNumber"],
        q.kCGWindowImageBoundsIgnoreFraming | q.kCGWindowImageBestResolution)
    if not image:
        sys.exit("Allow Terminal under Privacy & Security > Screen & System Audio Recording.")
    if q.CGImageGetBitsPerPixel(image) != 32 or (
            q.CGImageGetBitmapInfo(image) & q.kCGBitmapByteOrderMask) != q.kCGBitmapByteOrder32Little:
        sys.exit("Unsupported mirror pixel format.")
    bounds = w["kCGWindowBounds"]
    columns, rows = sample_offsets(q.CGImageGetWidth(image), q.CGImageGetHeight(image),
                                   q.CGImageGetBytesPerRow(image), bounds["Width"], bounds["Height"])
    return bytes(q.CGDataProviderCopyData(q.CGImageGetDataProvider(image))), columns, rows


def matches(frame, pattern, dy=0):
    data, columns, rows = frame
    tolerance = pattern.get("tolerance", 35)
    points = pattern["points"]
    allowed_misses = int(len(points) * (1 - pattern.get("fraction", 0.88)) + 1e-8)
    for x, y, red, green, blue in points:
        offset = rows[y + dy] + columns[x]
        if (abs(data[offset] - blue) > tolerance or abs(data[offset + 1] - green) > tolerance
                or abs(data[offset + 2] - red) > tolerance):
            allowed_misses -= 1
            if allowed_misses < 0:
                return False
    return True


def find_control(frame, rules):
    queue_rule = next(
        (rule for rule in rules if rule["name"] == "Open queued Pass Royale rewards"),
        None,
    )
    queue_visible = bool(
        queue_rule and all(matches(frame, pattern) for pattern in queue_rule["patterns"])
    )
    # When the floating queue tile covers a tier button, claim the exposed
    # green Free Pass control first.
    ordered_rules = sorted(
        rules,
        key=lambda rule: (
            0
            if rule["name"] == "Accept overflow gold"
            else 1 if rule.get("greenButton") else 2
        ),
    )
    for rule in ordered_rules:
        if not all(matches(frame, pattern) for pattern in rule["patterns"]):
            continue
        green_button = rule.get("greenButton")
        if green_button:
            cover = green_button.get("coveredBy") if queue_visible else None
            point = find_green_claim(frame, green_button, cover)
            if point:
                return rule, point
            continue
        x, y = rule["tap"]
        button = rule.get("movingButton")
        if not button:
            return rule, (x, y)
        for row in range(button["minY"], button["maxY"] + 1):
            if matches(frame, button["pattern"], row - y):
                return rule, (x, row)
    return None


def find_green_claim(frame, region, cover=None):
    """Find a wide green Claim control in the Free Pass reward lane."""
    data, columns, rows = frame
    active_rows = []
    for y in range(region["minY"], region["maxY"] + 1):
        hits = []
        for x in range(region["minX"], region["maxX"] + 1):
            offset = rows[y] + columns[x]
            blue, green, red = data[offset : offset + 3]
            if green > 120 and green > red * 1.25 and green > blue * 1.12:
                hits.append(x)
        if len(hits) >= 20 and hits[-1] - hits[0] >= 35:
            active_rows.append((y, sum(hits) / len(hits)))

    groups = []
    for row in active_rows:
        if not groups or row[0] - groups[-1][-1][0] > 2:
            groups.append([row])
        else:
            groups[-1].append(row)
    candidates = [group for group in groups if 14 <= group[-1][0] - group[0][0] <= 65]
    for group in candidates:
        x = round(sum(center for _, center in group) / len(group))
        y = round((group[0][0] + group[-1][0]) / 2)
        if cover and cover["minX"] <= x <= cover["maxX"] and cover["minY"] <= y <= cover["maxY"]:
            continue
        return x, y
    return None


def click(w, point):
    current = mirror()
    bounds = w["kCGWindowBounds"]
    if current["kCGWindowNumber"] != w["kCGWindowNumber"] or current["kCGWindowBounds"] != bounds:
        return "Mirror window moved or resized"
    x = bounds["X"] + phone_axis(point[0], WIDTH, bounds["Width"], 8, 8)
    y = bounds["Y"] + phone_axis(point[1], HEIGHT, bounds["Height"], 38, 8)
    # AppKit screen coordinates start at the bottom of the primary display.
    screen_height = q.CGDisplayBounds(q.CGMainDisplayID()).size.height
    hit = AppKit.NSWindow.windowNumberAtPoint_belowWindowWithWindowNumber_((x, screen_height - y), 0)
    if hit != w["kCGWindowNumber"]:
        owner = next((v.get("kCGWindowOwnerName") for v in windows() if v["kCGWindowNumber"] == hit), None)
        return f"{owner or 'Another window'} covers the reward point"
    for kind in (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp):
        event = q.CGEventCreateMouseEvent(None, kind, (x, y), q.kCGMouseButtonLeft)
        q.CGEventPost(q.kCGHIDEventTap, event)
        time.sleep(0.035)
    return None


def scroll(w, delta):
    """Scroll the Pass Royale lane in phone coordinates."""
    bounds = w["kCGWindowBounds"]
    x = bounds["X"] + phone_axis(270, WIDTH, bounds["Width"], 8, 8)
    y = bounds["Y"] + phone_axis(720, HEIGHT, bounds["Height"], 38, 8)
    hit = AppKit.NSWindow.windowNumberAtPoint_belowWindowWithWindowNumber_(
        (x, q.CGDisplayBounds(q.CGMainDisplayID()).size.height - y), 0
    )
    if hit != w["kCGWindowNumber"]:
        return "Another window covers iPhone Mirroring"
    event = q.CGEventCreateScrollWheelEvent(None, q.kCGScrollEventUnitPixel, 1, delta)
    q.CGEventSetLocation(event, (x, y))
    q.CGEventPost(q.kCGHIDEventTap, event)
    time.sleep(0.45)
    return None


def screen_changed(before, after):
    data_a, columns_a, rows_a = before
    data_b, columns_b, rows_b = after
    difference = 0
    samples = 0
    for y in range(180, 1100, 40):
        for x in range(35, 510, 35):
            a = rows_a[y] + columns_a[x]
            b = rows_b[y] + columns_b[x]
            difference += sum(abs(data_a[a + channel] - data_b[b + channel]) for channel in range(3))
            samples += 3
    return difference / samples > 7


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Identify the current screen without tapping")
    args = parser.parse_args()
    rules = json.loads(RULES.read_text())
    w = mirror(include_offscreen=True)
    if not q.CGPreflightScreenCaptureAccess():
        q.CGRequestScreenCaptureAccess()
        sys.exit("Allow Screen & System Audio Recording for Terminal, reopen Terminal, and rerun.")
    if not args.check:
        if not q.CGPreflightPostEventAccess():
            q.CGRequestPostEventAccess()
            sys.exit("Allow Accessibility for Terminal in System Settings, reopen Terminal, and rerun.")
        AppKit.NSApplication.sharedApplication()
        active = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(w["kCGWindowOwnerPID"])
        active.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
        time.sleep(0.3)
    counts = Counter()
    misses = 0
    last = None
    paused = None
    pending_claim = None
    queue_opened = False
    scroll_direction = 600
    scroll_stalled = 0
    completed_scroll_directions = set()
    scroll_attempts = 0
    same_screen_since = time.monotonic()
    while sum(counts.values()) < 2000:
        w = mirror(include_offscreen=args.check)
        frame = capture(w)
        active_rules = (
            [rule for rule in rules if rule["name"] != "Open queued Pass Royale rewards"]
            if queue_opened
            else rules
        )
        control = find_control(frame, active_rules)
        if args.check:
            print(control[0]["name"] if control else "No recognized reward on this screen.")
            return
        if not control:
            misses += 1
            if misses >= 8:
                pass_rule = next(
                    (rule for rule in rules if rule.get("greenButton")), None
                )
                if (
                    pass_rule
                    and all(matches(frame, pattern) for pattern in pass_rule["patterns"])
                    and scroll_attempts < 30
                ):
                    if len(completed_scroll_directions) == 2:
                        print("Scanned the Pass Royale lane in both directions.")
                        break
                    blocker = scroll(w, scroll_direction)
                    if blocker:
                        print(f"Paused. {blocker}. Uncover iPhone Mirroring to resume.")
                        time.sleep(0.5)
                        continue
                    next_frame = capture(mirror())
                    scroll_attempts += 1
                    if screen_changed(frame, next_frame):
                        scroll_stalled = 0
                    else:
                        scroll_stalled += 1
                        if scroll_stalled >= 2:
                            completed_scroll_directions.add(scroll_direction)
                            scroll_direction *= -1
                            scroll_stalled = 0
                    misses = 0
                    continue
                print("Stopped on an unrecognized screen or at the end of the queue.")
                break
            time.sleep(0.4)
            continue
        misses = 0
        rule, point = control
        if pending_claim and pending_claim[0] == rule["name"]:
            previous = pending_claim[1]
            previous_frame = pending_claim[2]
            if (
                abs(previous[0] - point[0]) <= 10
                and abs(previous[1] - point[1]) <= 12
                and not screen_changed(previous_frame, frame)
            ):
                time.sleep(1.0)
                settled = capture(mirror())
                if not screen_changed(previous_frame, settled):
                    print(
                        "The same Claim button remained after the tap. "
                        "Stopping without tapping it again."
                    )
                    break
                pending_claim = None
                misses = 0
                continue
        pending_claim = None
        if not paused and rule["name"] == last and time.monotonic() - same_screen_since > 45:
            print("The same reward screen persisted for 45 seconds. Reopen it and rerun.")
            break
        blocker = click(w, point)
        if blocker:
            if blocker != paused:
                print(f"Paused. {blocker}. Uncover iPhone Mirroring to resume automatically.", flush=True)
            paused = blocker
            time.sleep(0.5)
            continue
        if paused or rule["name"] != last:
            print(rule["name"], flush=True)
            same_screen_since = time.monotonic()
        paused = None
        last = rule["name"]
        if rule["name"] == "Open queued Pass Royale rewards":
            queue_opened = True
        if rule["name"] == "Free Pass lane claim":
            pending_claim = (rule["name"], point, frame)
        counts[last] += 1
        time.sleep(rule.get("delay", 300) / 1000)
    print("Taps by screen:", dict(counts))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
