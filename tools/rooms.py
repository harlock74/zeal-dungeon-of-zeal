#!/usr/bin/env python3
"""Pack checked SDK tile layers with this game's collision and object records."""
import argparse
from pathlib import Path
import sys
import xml.etree.ElementTree as ElementTree

sys.dont_write_bytecode = True
from validate_assets import read_rooms, room_error, dungeon_rooms, solid_tile_numbers

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def pack_rooms(room_sources, build_dir):
    """Pack ZTR2 room tiles and a generated wall table; ZTF1 is the sole gameplay object store."""
    runtime_dir = build_dir / "runtime/assets/rooms"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    flags = bytearray(32)
    for tile in solid_tile_numbers():
        flags[tile // 8] |= 1 << (tile % 8)
    generated = build_dir / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    walls = generated / "room_walls.c"
    source = (
        '#include <stdint.h>\nconst uint8_t room_solid_tiles[32] = {'
        + ','.join(str(value) for value in flags) + '};\n')
    if not walls.exists() or walls.read_text() != source:
        walls.write_text(source)
    for (floor, room), data in sorted(room_sources.items()):
        map_name = Path(data["name"])
        converted = (build_dir / "maps" / map_name.with_suffix(".ztm")).read_bytes()
        expected = bytes(
            255 if empty else tile
            for tile, empty in zip(data["tiles"], data["empty"])
        )
        if converted != expected:
            room_error(data["name"], "SDK tile conversion differs from checked layer")
        # SDK empty is255; this streamed format has always stored blank cell0.
        tiles = bytes(
            0 if empty else tile
            for tile, empty in zip(converted, data["empty"])
        )
        collision = bytearray(125)
        for index, solid in enumerate(data["solid"]):
            collision[index // 8] |= solid << (index % 8)
        derived = bytearray(125)
        for index, tile in enumerate(tiles[80:1080]):
            if flags[tile // 8] & (1 << (tile % 8)):
                derived[index // 8] |= 1 << (index % 8)
        if derived != collision:
            room_error(data["name"], "stored tile numbers cannot reproduce solid properties")
        header = b"ZTR2" + bytes([0, floor, room, 0])
        (runtime_dir / map_name.with_suffix(".ztr")).write_bytes(
            header + tiles
        )

    # Floor indexes contain fixed-size object records, not duplicated tile maps.
    for floor in range(8):
        index_data = bytearray(b"ZTF1")
        for room in range(9):
            objects = room_sources[floor, room]["objects"]
            index_data += bytes([len(objects)])
            index_data += b"".join(bytes(record) for record in objects)
            index_data += bytes((16 - len(objects)) * 4)
        (runtime_dir / f"f{floor + 1}.ztf").write_bytes(index_data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=PROJECT_ROOT / "build")
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.extract:
        # Room-local inputs for the existing SDK converter, generated only in build/.
        directory = args.build_dir / "maps/source"
        directory.mkdir(parents=True, exist_ok=True)
        for name, root in dungeon_rooms().items():
            data = ElementTree.tostring(root, encoding="UTF-8", xml_declaration=True)
            path = directory / name
            if not path.exists() or path.read_bytes() != data:
                path.write_bytes(data)
        return
    rooms = read_rooms()
    if not args.check:
        pack_rooms(rooms, args.build_dir)
    print("Tiled room checks PASS: 72 playable sources, 8 floors; "
          "authoritative solid/door properties and typed objects.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, ElementTree.ParseError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
