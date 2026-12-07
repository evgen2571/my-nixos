// SPDX-License-Identifier: GPL-2.0-or-later
// Included in nvm_dynamic_keymap.c to use its resolved EEPROM capacities.
// The build extracts this from the ELF. The application HEX excludes .eeprom.
#if defined(QMK_SETTINGS) || defined(RGBLIGHT_ENABLE) || defined(RGB_MATRIX_ENABLE) || defined(BACKLIGHT_ENABLE) || defined(VIALRGB_ENABLE)
#    error Update the Sofle compatibility check for QMK settings or lighting support.
#endif

const struct {
    uint8_t uid[8];
    uint16_t values[12];
} sofle_capabilities __attribute__((used, section(".eeprom"))) = {
    VIAL_KEYBOARD_UID,
    {
        VIA_PROTOCOL_VERSION, VIAL_PROTOCOL_VERSION, MATRIX_ROWS, MATRIX_COLS,
        DYNAMIC_KEYMAP_LAYER_COUNT, NUM_ENCODERS, DYNAMIC_KEYMAP_MACRO_COUNT,
        DYNAMIC_KEYMAP_MACRO_EEPROM_SIZE, VIAL_TAP_DANCE_ENTRIES,
        VIAL_COMBO_ENTRIES, VIAL_KEY_OVERRIDE_ENTRIES, VIAL_ALT_REPEAT_KEY_ENTRIES,
    },
};
