#!/usr/bin/env python3
"""Package Dungeon of Zeal's generated assets with the stock ZAR packer."""
import argparse
from itertools import groupby
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

FLOORS = 8
ROOMS_PER_FLOOR = 9
ZAR_HEADER = struct.Struct("<3sBB")
ZAR_ENTRY = struct.Struct("<HH8s3s")
ZAR_MAX_SIZE = 65535


def encode(payload):
    """Encode literal packets and runs, each covering up to 128 output bytes."""
    packed = bytearray()
    literal = bytearray()

    def flush_literals():
        for start in range(0, len(literal), 128):
            packet = literal[start:start + 128]
            packed.append(len(packet) - 1)
            packed.extend(packet)
        literal.clear()

    for value, run in groupby(payload):
        count = sum(1 for _ in run)
        if count < 3:
            literal.extend([value] * count)
            continue
        flush_literals()
        for start in range(0, count, 128):
            packed.extend((0x80 | (min(128, count - start) - 1), value))
    flush_literals()
    return packed


def collect(runtime):
    assets = {name: (runtime / name).read_bytes()
              for name in ("splash.ztr", "zdungeon.ztp", "zdungeon.zts")}
    largest = 0
    for floor in range(FLOORS):
        floor_name = f"f{floor + 1}.ztf"
        data = (runtime / "rooms" / floor_name).read_bytes()
        if len(data) != 589:
            raise ValueError(f"{floor_name}: expected 589 bytes, got {len(data)}")
        assets[floor_name] = data[:4] + encode(data[4:])
        largest = max(largest, len(assets[floor_name]))
        for room in range(ROOMS_PER_FLOOR):
            row, column = divmod(room, 3)
            source = f"f{floor + 1}_r{row}_{column}.ztr"
            name = f"f{floor + 1}r{row}{column}.ztr"
            data = (runtime / "rooms" / source).read_bytes()
            if len(data) != 1208:
                raise ValueError(f"{source}: expected 1208 bytes, got {len(data)}")
            assets[name] = data[:8] + encode(data[8:])
            largest = max(largest, len(assets[name]))
    return assets, largest


def index_archive(data, assets, largest):
    if ZAR_HEADER.unpack_from(data) != (b"ZAR", 0, len(assets)):
        raise ValueError("Unexpected ZAR header")
    position = ZAR_HEADER.size + ZAR_ENTRY.size * len(assets)
    indexes = {}
    for index in range(len(assets)):
        offset = ZAR_HEADER.size + ZAR_ENTRY.size * index
        start, size, base, ext = ZAR_ENTRY.unpack_from(data, offset)
        basename = base.rstrip(b"\0").decode("ascii")
        name = f"{basename}.{ext.decode('ascii')}"
        if (name not in assets or name in indexes or start != position
                or data[start:start + size] != assets[name]):
            raise ValueError(f"Invalid ZAR entry {name}")
        indexes[name] = index
        position += size
    if position != len(data):
        raise ValueError("Unexpected ZAR payload length")
    for floor in range(FLOORS):
        base = indexes["f1.ztf"] + floor * (ROOMS_PER_FLOOR + 1)
        if indexes[f"f{floor + 1}.ztf"] != base:
            raise ValueError("Unexpected floor entry order")
        for room in range(ROOMS_PER_FLOOR):
            row, column = divmod(room, 3)
            if indexes[f"f{floor + 1}r{row}{column}.ztr"] != base + room + 1:
                raise ValueError("Unexpected room entry order")
    return (
        "/* Generated from the ZAR directory by tools/pack_archive.py. */\n"
        "#pragma once\n"
        f"#define ASSET_COUNT {len(indexes)}\n"
        f"#define ASSET_DIRECTORY_END {ZAR_HEADER.size + ZAR_ENTRY.size * len(indexes)}\n"
        f"#define ASSET_PACKED_SIZE {largest}\n"
        f"#define ASSET_FLOOR_BASE {indexes['f1.ztf']}\n"
        f"#define ASSET_FLOOR_STRIDE {ROOMS_PER_FLOOR + 1}\n"
        f"#define ASSET_SPLASH {indexes['splash.ztr']}\n"
        f"#define ASSET_PALETTE {indexes['zdungeon.ztp']}\n"
        f"#define ASSET_TILESET {indexes['zdungeon.zts']}\n"
    ).encode()


def publish(data, path):
    if path.exists() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as work:
        staged = Path(work) / path.name
        staged.write_bytes(data)
        staged.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("packer", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()

    assets, largest = collect(args.runtime)
    size = ZAR_HEADER.size + len(assets) * ZAR_ENTRY.size + sum(map(len, assets.values()))
    if size > ZAR_MAX_SIZE:
        raise ValueError(f"zdungeon.zar requires {size} bytes, limit is {ZAR_MAX_SIZE}")
    with TemporaryDirectory() as work:
        inputs = Path(work) / "assets"
        inputs.mkdir()
        for name, data in assets.items():
            (inputs / name).write_bytes(data)
        output = Path(work) / args.archive.name
        run = subprocess.run([sys.executable, str(args.packer), "-i", str(inputs), "-o", str(output)],
                             stdout=subprocess.PIPE, text=True, check=True)
        if not output.is_file() or output.stat().st_size != size:
            raise ValueError(f"ZAR packer failed to write {size} bytes\n{run.stdout}")
        data = output.read_bytes()
    header = index_archive(data, assets, largest)
    publish(data, args.archive)
    publish(header, args.index)
    print(f"{args.archive.name}: {len(assets)} entries, {size} of {ZAR_MAX_SIZE} bytes")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
