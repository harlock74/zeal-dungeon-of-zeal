#include <string.h>
#include <zos_sys.h>
#include "assets.h"

static zar_file_t archive = { -1, 0, 0 };
static uint8_t backing[511 + (ASSET_PACKED_SIZE > 512 ? ASSET_PACKED_SIZE : 512)];

uint8_t* assets_buffer(void)
{
    return (uint8_t*)(((uintptr_t)backing + 511) & ~(uintptr_t)511);
}

uint8_t assets_open(void)
{
    zos_err_t error = zar_file_open("zdungeon.zar", &archive);
    /* Autostart has no executable pathname. HostFS contains the package in
       that case; an installed game opens it in its current directory. */
    if (error == ERR_NO_SUCH_ENTRY && chdir("H:/") == ERR_SUCCESS)
        error = zar_file_open("zdungeon.zar", &archive);
    if (error != ERR_SUCCESS)
        return 1;
    if (archive.version != 0 || archive.file_count != ASSET_COUNT) {
        assets_close();
        return 1;
    }
    return 0;
}

void assets_close(void)
{
    if (archive.fd >= 0) {
        zar_file_close(&archive);
        archive.fd = -1;
    }
}

uint8_t assets_find(uint8_t index, zar_entry_t* entry)
{
    return zar_entry_from_index(&archive, index, entry) != ERR_SUCCESS
        || entry->position < ASSET_DIRECTORY_END;
}

uint8_t assets_read(zar_entry_t* entry, void* buffer, uint16_t size)
{
    uint16_t count = size;
    return zar_entry_read(&archive, entry, buffer, &count) != ERR_SUCCESS || count != size;
}

/* HL and DE walk the input and output. The alternate BC and DE track bytes
   remaining so each packet can be bounded before copying. This loop makes
   no calls. Control bit 7 selects a run and the low bits encode length - 1.
   LDIR copies literals or extends a run from its first byte. */
static uint8_t unpack(const uint8_t* input, uint8_t* output, uint16_t left, uint16_t space)
    __naked
{
    input; output; left; space;
    __asm
        push ix
        ld ix,#0
        add ix,sp
        exx
        ld c,4(ix)
        ld b,5(ix)
        ld e,6(ix)
        ld d,7(ix)
        pop ix
    001$:
        ld a,b
        or a,c
        jr z,006$
        dec bc
        exx
        ld b,(hl)
        inc hl
        ld a,b
        and a,#0x7f
        inc a
        ld c,a

        exx
        ld l,a
        ld a,e
        sub a,l
        ld e,a
        jr nc,002$
        ld a,d
        or a,a
        jr z,007$
        dec d
    002$:
        exx
        bit 7,b
        ld b,#0
        jr z,004$
        exx
        ld a,b
        or a,c
        jr z,007$
        dec bc
        exx
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        dec c
        jr z,005$
        push hl
        ld h,d
        ld l,e
        dec hl
        ldir
        pop hl
        jr 005$
    004$:
        ld a,c
        exx
        ld l,a
        ld a,c
        sub a,l
        ld c,a
        jr nc,003$
        ld a,b
        or a,a
        jr z,007$
        dec b
    003$:
        exx
        ldir
    005$:
        exx
        jr 001$
    006$:
        ld a,d
        or a,e
        jr z,008$
    007$:
        ld a,#1
    008$:
        exx
        pop hl
        pop bc
        pop bc
        jp (hl)
    __endasm;
}

uint8_t assets_unpack(uint8_t index, void* header, uint8_t header_size, void* output,
    uint16_t output_size)
{
    zar_entry_t entry;
    uint8_t* packed = assets_buffer();
    if (assets_find(index, &entry))
        return 1;
    if (entry.size <= header_size || entry.size > ASSET_PACKED_SIZE
        || assets_read(&entry, packed, entry.size))
        return 2;
    memcpy(header, packed, header_size);
    return unpack(packed + header_size, output, entry.size - header_size, output_size) ? 2 : 0;
}
