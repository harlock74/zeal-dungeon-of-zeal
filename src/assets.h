#pragma once
#include <zar.h>
#include "asset_index.h"

uint8_t assets_open(void);
void assets_close(void);
/* The 512-byte startup upload buffer is also the room decoder's input. */
uint8_t* assets_buffer(void);
uint8_t assets_find(uint8_t index, zar_entry_t* entry);
uint8_t assets_read(zar_entry_t* entry, void* buffer, uint16_t size);
/* Return 1 if the entry cannot be found and 2 if it cannot be decoded. */
uint8_t assets_unpack(uint8_t index, void* header, uint8_t header_size, void* output,
    uint16_t output_size);
