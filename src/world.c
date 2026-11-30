#include <stdint.h>
#include <string.h>
#include "assets.h"
#include "game.h"
#include "input.h"
#include "sound.h"
#include "world.h"
#include "video.h"
uint8_t room_tiles[1200];
FloorRoom* current_room = floor_rooms;
static RoomObject title_objects[2];
#ifdef ZDUNGEON_TEST
extern uint16_t test_clock(void);
uint16_t room_load_max, floor_load_max;
#endif
static uint8_t header[8];
uint8_t world_load(uint8_t floor, uint8_t room)
{
    uint8_t failed;
#ifdef ZDUNGEON_TEST
    uint16_t begin = test_clock(), elapsed;
#endif
    if (floor >= FLOOR_COUNT || room >= ROOMS_PER_FLOOR)
        return 1;
    failed = assets_unpack(ASSET_FLOOR_BASE + floor * ASSET_FLOOR_STRIDE + 1 + room,
        header, sizeof(header), room_tiles, sizeof(room_tiles));
    if (failed)
        return failed;
    if (memcmp(header, "ZTR2", 4) || header[4] != 0
        || header[5] != floor || header[6] != room || header[7] != 0)
        return 2;
    current_room = floor_rooms + room;
#ifdef ZDUNGEON_TEST
    elapsed = test_clock() - begin;
    if (elapsed > room_load_max)
        room_load_max = elapsed;
#endif
    return 0;
}
/* Title reuses the tile buffer and retains its own two legacy value records.
   The two value records contain kind7/8, cell x/y and digit width. */
static zar_entry_t title_entry;
static uint8_t title_pending;
uint8_t world_splash(void)
{
    title_pending = 0;
    if (assets_find(ASSET_SPLASH, &title_entry))
        return 1;
    if (title_entry.size != sizeof(header) + 2 * sizeof(room_tiles) + sizeof(solid)
            + sizeof(title_objects)
        || assets_read(&title_entry, header, sizeof(header)) || memcmp(header, "ZTR1", 4)
        || header[4] != 2 || header[5] != 255 || header[6] != 255 || header[7] != 2
        || assets_read(&title_entry, room_tiles, sizeof(room_tiles))
        || assets_read(&title_entry, solid, sizeof(solid))
        || assets_read(&title_entry, title_objects, sizeof(title_objects)))
        return 2;
    title_pending = 1;
    return 0;
}
uint8_t world_splash_text(void)
{
    if (!title_pending)
        return 1;
    title_pending = 0;
    return assets_read(&title_entry, room_tiles, sizeof(room_tiles)) ? 2 : 0;
}
FloorRoom floor_rooms[9];
static uint8_t floor_error(uint8_t error)
{
    uint8_t i;
    for (i = 0; i < 9; ++i)
        floor_rooms[i].count = 0;
    return error;
}
uint8_t world_floor(uint8_t floor)
{
    uint8_t i, failed;
#ifdef ZDUNGEON_TEST
    uint16_t begin = test_clock(), elapsed;
#endif
    if (floor >= FLOOR_COUNT)
        return floor_error(1);
    failed = assets_unpack(ASSET_FLOOR_BASE + floor * ASSET_FLOOR_STRIDE, header, 4,
        floor_rooms, sizeof(floor_rooms));
    if (failed)
        return floor_error(failed);
    if (memcmp(header, "ZTF1", 4))
        return floor_error(2);
    for (i = 0; i < 9; ++i)
        if (floor_rooms[i].count > 16)
            return floor_error(3);
#ifdef ZDUNGEON_TEST
    elapsed = test_clock() - begin;
    if (elapsed > floor_load_max)
        floor_load_max = elapsed;
#endif
    return 0;
}
RoomObject* world_find(uint8_t room, uint8_t kind, uint8_t nth)
{
    FloorRoom* r = floor_rooms + room;
    RoomObject* object = r->objects;
    uint8_t count = r->count;
    for (; count; --count, ++object)
        if (object->kind == kind) {
            if (!nth)
                return object;
            --nth;
        }
    return 0;
}
