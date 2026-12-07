// SPDX-License-Identifier: GPL-2.0-or-later
// Included in dynamic_keymap.c to access the resolved EEPROM capacities.
#include "vialrgb.h"

#if !defined(RP2040) || !defined(EE_HANDS) || !defined(QMK_SETTINGS) || !defined(VIALRGB_ENABLE) || !defined(MOUSEKEY_ENABLE)
#    error Expected the VOSKHOD RP2040 Vial feature set.
#endif
#if defined(INIT_EE_HANDS_LEFT) == defined(INIT_EE_HANDS_RIGHT)
#    error Select exactly one VOSKHOD half.
#endif

_Static_assert(offsetof(qmk_settings_proto_t, qsid) == 0, "QMK settings table changed");
_Static_assert(WEAR_LEVELING_RP2040_FLASH_BASE % FLASH_SECTOR_SIZE == 0 &&
                   WEAR_LEVELING_BACKING_SIZE % FLASH_SECTOR_SIZE == 0,
               "Emulated EEPROM must use whole flash sectors");

const struct {
    uint8_t uid[8];
    uint16_t values[17];
} sofle_capabilities __attribute__((used)) = {
    VIAL_KEYBOARD_UID,
    {
        VIA_PROTOCOL_VERSION, VIAL_PROTOCOL_VERSION, MATRIX_ROWS, MATRIX_COLS,
        DYNAMIC_KEYMAP_LAYER_COUNT, NUM_ENCODERS, DYNAMIC_KEYMAP_MACRO_COUNT,
        DYNAMIC_KEYMAP_MACRO_EEPROM_SIZE, VIAL_TAP_DANCE_ENTRIES,
        VIAL_COMBO_ENTRIES, VIAL_KEY_OVERRIDE_ENTRIES, sizeof(qmk_settings_proto_t),
        VIALRGB_PROTOCOL_VERSION, RGB_MATRIX_MAXIMUM_BRIGHTNESS,
#ifdef INIT_EE_HANDS_LEFT
        1,
#else
        0,
#endif
        WEAR_LEVELING_RP2040_FLASH_BASE / FLASH_SECTOR_SIZE,
        WEAR_LEVELING_BACKING_SIZE / FLASH_SECTOR_SIZE,
    },
};
