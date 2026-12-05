"""Pure-Python USB HID Report Descriptor parser and sysfs hidraw discovery.

Uses only Python standard library modules (`os`, `glob`, `dataclasses`, `pathlib`)
so it runs reliably inside Decky Loader's frozen Python environment without
needing `termios`, `hidapi`, or `ctypes`.
"""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass

# Known ASUS ROG Ally USB IDs
ASUS_VID = 0x0B05
ROG_ALLY_PIDS = (0x1B4C, 0x1ABE)

# HID Usage Page / Usage pairs used by ROG Ally / Xbox Ally X.
# The LED/effect collection is 0xFF31:0x0079 (report ID 0x5D). Older builds
# selected 0xFF31:0x0080, which is the animation collection served by 0x5E.
RGB_USAGE_PAGE = 0xFF31
RGB_USAGE = 0x0079
RGB_USAGE_LEGACY = 0x0080

DYNLIGHT_USAGE_PAGE = 0x0059
DYNLIGHT_USAGE = 0x0001


@dataclass(frozen=True)
class HidrawDeviceInfo:
    """Metadata for a discovered `/dev/hidraw*` node."""

    path: str
    sysfs_name: str
    vid: int
    pid: int
    name: str
    collections: tuple[tuple[int, int], ...]
    reports: tuple[tuple[int, str, int], ...] = ()

    def has_collection(self, usage_page: int, usage: int) -> bool:
        return (usage_page, usage) in self.collections

    def has_report(self, report_id: int, report_type: str) -> bool:
        return any(
            rid == report_id and rtype == report_type
            for rid, rtype, _size in self.reports
        )


def parse_top_level_collections(descriptor: bytes) -> list[tuple[int, int]]:
    """Parse a USB HID Report Descriptor and return `(usage_page, usage)` pairs.

    Extracts top-level `Collection` items (depth 0 -> 1) according to the
    USB HID 1.11 specification. Handles short items (1/2/4-byte payloads),
    long items (`0xFE`), Global `Usage Page`, Local `Usage` (including 4-byte
    extended usages), and Main `Collection` / `End Collection`.
    """
    collections: list[tuple[int, int]] = []
    usage_page = 0
    local_usages: list[int] = []
    depth = 0
    i = 0
    length = len(descriptor)

    while i < length:
        prefix = descriptor[i]
        i += 1

        # Long item format: 0xFE, bDataSize, bLongItemTag, data...
        if prefix == 0xFE:
            if i + 2 > length:
                break
            data_size = descriptor[i]
            i += 2 + data_size
            continue

        size_code = prefix & 0x03
        data_size = 4 if size_code == 3 else size_code
        item_type = (prefix >> 2) & 0x03  # 0=Main, 1=Global, 2=Local
        tag = (prefix >> 4) & 0x0F

        if i + data_size > length:
            break

        raw = descriptor[i : i + data_size]
        i += data_size
        value = int.from_bytes(raw, "little", signed=False) if data_size else 0

        if item_type == 1:  # Global
            if tag == 0x00:  # Usage Page
                usage_page = value
        elif item_type == 2:  # Local
            if tag == 0x00:  # Usage
                local_usages.append(value)
        elif item_type == 0:  # Main
            if tag == 0x0A:  # Collection
                if depth == 0:
                    if local_usages:
                        first_usage = local_usages[0]
                        if first_usage > 0xFFFF:
                            tlc_page = (first_usage >> 16) & 0xFFFF
                            tlc_usage = first_usage & 0xFFFF
                        else:
                            tlc_page = usage_page
                            tlc_usage = first_usage
                        pair = (tlc_page, tlc_usage)
                        if pair not in collections:
                            collections.append(pair)
                depth += 1
            elif tag == 0x0C:  # End Collection
                if depth > 0:
                    depth -= 1
            # Any Main item resets local state
            local_usages.clear()

    return collections


def parse_reports(descriptor: bytes) -> list[tuple[int, str, int]]:
    """Return `(report_id, type, byte_size)` for Input/Output/Feature items.

    `type` is `"input"`, `"output"` or `"feature"`. The size excludes the
    report ID byte, matching the values shown by `hidrd`/`usbhid-dump`.
    """
    reports: list[tuple[int, str, int]] = []
    report_id = 0
    report_size = 0
    report_count = 0
    i = 0
    length = len(descriptor)

    while i < length:
        prefix = descriptor[i]
        i += 1
        if prefix == 0xFE:  # long item
            if i + 2 > length:
                break
            data_size = descriptor[i]
            i += 2 + data_size
            continue

        size_code = prefix & 0x03
        data_size = 4 if size_code == 3 else size_code
        item_type = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        if i + data_size > length:
            break
        raw = descriptor[i : i + data_size]
        i += data_size
        value = int.from_bytes(raw, "little", signed=False) if data_size else 0

        if item_type == 1:  # Global
            if tag == 0x07:
                report_size = value
            elif tag == 0x08:
                report_id = value
            elif tag == 0x09:
                report_count = value
        elif item_type == 0:  # Main
            report_type = {0x08: "input", 0x09: "output", 0x0B: "feature"}.get(tag)
            if report_type is not None:
                byte_size = (report_size * report_count + 7) // 8
                entry = (report_id, report_type, byte_size)
                if entry not in reports:
                    reports.append(entry)

    return reports


def _parse_uevent(uevent_text: str) -> tuple[int, int, str]:
    """Extract `(vid, pid, name)` from a hidraw `device/uevent` file."""
    vid = 0
    pid = 0
    name = ""
    for line in uevent_text.splitlines():
        if line.startswith("HID_ID="):
            parts = line.split("=", 1)[1].split(":")
            if len(parts) == 3:
                try:
                    vid = int(parts[1], 16)
                    pid = int(parts[2], 16)
                except ValueError:
                    pass
        elif line.startswith("HID_NAME="):
            name = line.split("=", 1)[1].strip()
    return vid, pid, name


def find_hidraw_devices(
    vids: tuple[int, ...] = (ASUS_VID,),
    pids: tuple[int, ...] = ROG_ALLY_PIDS,
    sysfs_hidraw_dir: str = "/sys/class/hidraw",
    dev_dir: str = "/dev",
) -> list[HidrawDeviceInfo]:
    """Enumerate matching `/dev/hidraw*` devices and parse their descriptors."""
    results: list[HidrawDeviceInfo] = []
    pattern = os.path.join(sysfs_hidraw_dir, "hidraw*")
    for entry in sorted(glob.glob(pattern)):
        sysfs_name = os.path.basename(entry)
        uevent_path = os.path.join(entry, "device", "uevent")
        desc_path = os.path.join(entry, "device", "report_descriptor")
        if not os.path.isfile(uevent_path) or not os.path.isfile(desc_path):
            continue
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="replace") as f:
                vid, pid, name = _parse_uevent(f.read())
        except OSError:
            continue

        if vids and vid not in vids:
            continue
        if pids and pid not in pids:
            continue

        try:
            with open(desc_path, "rb") as f:
                descriptor = f.read()
        except OSError:
            continue

        collections = tuple(parse_top_level_collections(descriptor))
        reports = tuple(parse_reports(descriptor))
        results.append(
            HidrawDeviceInfo(
                path=os.path.join(dev_dir, sysfs_name),
                sysfs_name=sysfs_name,
                vid=vid,
                pid=pid,
                name=name,
                collections=collections,
                reports=reports,
            )
        )
    return results


def find_ally_hid_paths(
    sysfs_hidraw_dir: str = "/sys/class/hidraw",
    dev_dir: str = "/dev",
) -> tuple[HidrawDeviceInfo | None, HidrawDeviceInfo | None]:
    """Return `(rgb_device, dynamic_lighting_device)` for ROG Ally / Xbox Ally X."""
    devices = find_hidraw_devices(
        vids=(ASUS_VID,),
        pids=ROG_ALLY_PIDS,
        sysfs_hidraw_dir=sysfs_hidraw_dir,
        dev_dir=dev_dir,
    )
    rgb_dev: HidrawDeviceInfo | None = None
    dynlight_dev: HidrawDeviceInfo | None = None

    def score(dev: HidrawDeviceInfo) -> int:
        value = 0
        if dev.has_collection(RGB_USAGE_PAGE, RGB_USAGE):
            value += 4
        if dev.has_collection(RGB_USAGE_PAGE, RGB_USAGE_LEGACY):
            value += 2
        if dev.has_report(0x5D, "feature"):
            value += 16
        if dev.has_report(0x5A, "feature"):
            value += 8
        return value

    candidates = [dev for dev in devices if score(dev) > 0]
    if candidates:
        rgb_dev = max(candidates, key=score)
    for dev in devices:
        if dev.has_collection(DYNLIGHT_USAGE_PAGE, DYNLIGHT_USAGE):
            dynlight_dev = dev
            break
    return rgb_dev, dynlight_dev
