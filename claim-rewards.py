#!/usr/bin/python3
"""Claim visible Clash Royale rewards through iPhone Mirroring on macOS."""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import AppKit
import Quartz as q

WIDTH, HEIGHT = 544, 1202
RULES = Path(__file__).with_name("reward-screens.json")


def windows():
    return q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, 0)


def mirror():
    for w in windows():
        if w.get("kCGWindowOwnerName") == "iPhone Mirroring" and w.get("kCGWindowLayer") == 0:
            return w
    sys.exit("Open iPhone Mirroring and its Clash Royale reward screen, then run again.")


def capture(w):
    image = q.CGWindowListCreateImage(
        q.CGRectNull, q.kCGWindowListOptionIncludingWindow, w["kCGWindowNumber"],
        q.kCGWindowImageBoundsIgnoreFraming | q.kCGWindowImageBestResolution)
    if not image:
        sys.exit("Allow Terminal under Privacy & Security > Screen & System Audio Recording.")
    size = q.CGImageGetWidth(image), q.CGImageGetHeight(image)
    if size != (WIDTH, HEIGHT):
        sys.exit(f"Mirror capture is {size[0]} × {size[1]}. This profile uses 544 × 1202.")
    if q.CGImageGetBitsPerPixel(image) != 32 or (
            q.CGImageGetBitmapInfo(image) & q.kCGBitmapByteOrderMask) != q.kCGBitmapByteOrder32Little:
        sys.exit("Unsupported mirror pixel format.")
    return bytes(q.CGDataProviderCopyData(q.CGImageGetDataProvider(image))), q.CGImageGetBytesPerRow(image)


def matches(frame, pattern, dy=0):
    data, stride = frame
    tolerance = pattern.get("tolerance", 35)
    points = pattern["points"]
    allowed_misses = int(len(points) * (1 - pattern.get("fraction", 0.88)) + 1e-8)
    for x, y, red, green, blue in points:
        offset = (y + dy) * stride + 4 * x
        if (abs(data[offset] - blue) > tolerance or abs(data[offset + 1] - green) > tolerance
                or abs(data[offset + 2] - red) > tolerance):
            allowed_misses -= 1
            if allowed_misses < 0:
                return False
    return True


def find_control(frame, rules):
    for rule in rules:
        if not all(matches(frame, pattern) for pattern in rule["patterns"]):
            continue
        x, y = rule["tap"]
        button = rule.get("movingButton")
        if not button:
            return rule, (x, y)
        for row in range(button["minY"], button["maxY"] + 1):
            if matches(frame, button["pattern"], row - y):
                return rule, (x, row)
    return None


def click(w, point):
    bounds = w["kCGWindowBounds"]
    x = bounds["X"] + point[0] * bounds["Width"] / WIDTH
    y = bounds["Y"] + point[1] * bounds["Height"] / HEIGHT
    # Check the window under the target immediately before posting the click.
    for visible in windows():
        rect = visible["kCGWindowBounds"]
        if rect["X"] <= x < rect["X"] + rect["Width"] and rect["Y"] <= y < rect["Y"] + rect["Height"]:
            if visible["kCGWindowNumber"] != w["kCGWindowNumber"]:
                sys.exit("Another window covers the reward. Bring iPhone Mirroring forward and rerun.")
            break
    else:
        sys.exit("Mirror window is unavailable.")
    for kind in (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp):
        event = q.CGEventCreateMouseEvent(None, kind, (x, y), q.kCGMouseButtonLeft)
        q.CGEventPost(q.kCGHIDEventTap, event)
        time.sleep(0.035)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Identify the current screen without tapping")
    args = parser.parse_args()
    rules = json.loads(RULES.read_text())
    w = mirror()
    if not q.CGPreflightScreenCaptureAccess():
        q.CGRequestScreenCaptureAccess()
        sys.exit("Allow Screen & System Audio Recording for Terminal, reopen Terminal, and rerun.")
    if not args.check:
        if not q.CGPreflightPostEventAccess():
            q.CGRequestPostEventAccess()
            sys.exit("Allow Accessibility for Terminal in System Settings, reopen Terminal, and rerun.")
        active = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(w["kCGWindowOwnerPID"])
        active.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
        time.sleep(0.3)
    counts = Counter()
    misses = 0
    last = None
    same_screen_since = time.monotonic()
    while sum(counts.values()) < 2000:
        w = mirror()
        control = find_control(capture(w), rules)
        if args.check:
            print(control[0]["name"] if control else "No recognized reward on this screen.")
            return
        if not control:
            misses += 1
            if misses >= 8:
                print("Stopped on an unrecognized screen or at the end of the queue.")
                break
            time.sleep(0.4)
            continue
        misses = 0
        rule, point = control
        if rule["name"] != last:
            print(rule["name"], flush=True)
            last = rule["name"]
            same_screen_since = time.monotonic()
        elif time.monotonic() - same_screen_since > 45:
            print("The same reward screen persisted for 45 seconds. Reopen it and rerun.")
            break
        click(w, point)
        counts[last] += 1
        time.sleep(rule.get("delay", 300) / 1000)
    print("Taps by screen:", dict(counts))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
