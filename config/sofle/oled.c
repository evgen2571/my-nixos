// SPDX-License-Identifier: GPL-2.0-or-later
#include QMK_KEYBOARD_H
#include "orbit.h"

_Static_assert(OLED_DISPLAY_HEIGHT == 32 && OLED_DISPLAY_WIDTH == 128,
               "Expected portrait Sofle OLEDs");
_Static_assert(sizeof(orbit[0]) == OLED_MATRIX_SIZE, "Saturn frame must fill the OLED");
_Static_assert(DYNAMIC_KEYMAP_LAYER_COUNT <= 10, "Layer label reserves one digit");

// Pixel adaptation of the NixOS snowflake (see README for attribution).
static const uint8_t snowflake[] = {
    0x00, 0x00, 0x00, 0x00, 0x00, 0x80, 0x80, 0x8c, 0xbc, 0xfc, 0xf0, 0xc0, 0x80, 0x80, 0x84, 0x9c,
    0x3c, 0xf8, 0xe0, 0xc0, 0xe0, 0xf8, 0x3c, 0x1c, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x03, 0x03, 0x03, 0x03, 0xe3, 0xf3, 0x7b, 0x1b, 0x0b, 0x03, 0x03, 0x03,
    0x03, 0x00, 0x01, 0x07, 0x0f, 0x0e, 0x88, 0xe0, 0xf0, 0xfc, 0xde, 0xcf, 0xc0, 0xc0, 0xc0, 0x80,
    0x01, 0x03, 0x03, 0x03, 0xf3, 0x7b, 0x3f, 0x0f, 0x07, 0x11, 0x70, 0xf0, 0xe0, 0x80, 0x00, 0xc0,
    0xc0, 0xc0, 0xc0, 0xd0, 0xd8, 0xde, 0xcf, 0xc7, 0xc0, 0xc0, 0xc0, 0xc0, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x20, 0x38, 0x3c, 0x1f, 0x07, 0x03, 0x07, 0x1f, 0x3c,
    0x39, 0x21, 0x01, 0x01, 0x03, 0x0f, 0x3f, 0x3d, 0x31, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00,
};

// Four columns per glyph, low bit at the top. Double each pixel to 8x14.
static const uint8_t digits[][4] = {
    {0x3e, 0x41, 0x41, 0x3e}, {0x40, 0x42, 0x7f, 0x40}, {0x62, 0x51, 0x49, 0x46},
    {0x22, 0x41, 0x49, 0x36}, {0x1c, 0x12, 0x11, 0x7f}, {0x27, 0x45, 0x45, 0x39},
    {0x3e, 0x49, 0x49, 0x32}, {0x01, 0x71, 0x0d, 0x03}, {0x36, 0x49, 0x49, 0x36},
    {0x26, 0x49, 0x49, 0x3e},
};
static const uint8_t english[][4] = {{0x7f, 0x49, 0x49, 0x41}, {0x7f, 0x06, 0x38, 0x7f}};
static const uint8_t russian[][4] = {{0x7f, 0x09, 0x19, 0x66}, {0x3f, 0x40, 0x40, 0x3f}};

static void draw_glyph(uint8_t x, uint8_t y, const uint8_t glyph[4]) {
    for (uint8_t col = 0; col < 8; col++) {
        for (uint8_t row = 0; row < 14; row++) {
            oled_write_pixel(x + col, y + row, glyph[col / 2] & (1 << (row / 2)));
        }
    }
}

static void render_status(void) {
    static const uint8_t divider[32] = {
        0,  0,  8, 8, 8, 8, 8, 8, 8, 0, 0, 8, 0, 0, 8, 28,
        62, 28, 8, 0, 0, 8, 0, 0, 8, 8, 8, 8, 8, 8, 8, 0,
    };
    oled_write_raw((const char *)snowflake, sizeof(snowflake));

    uint8_t wpm = get_current_wpm();
    draw_glyph(1, 38, digits[wpm / 100]);
    draw_glyph(12, 38, digits[wpm / 10 % 10]);
    draw_glyph(23, 38, digits[wpm % 10]);
    oled_set_cursor(1, 7);
    oled_write_P(PSTR("WPM"), false);
    oled_set_cursor(0, 9);
    oled_write_raw((const char *)divider, sizeof(divider));

    // XKB grp_led:scroll sends the second layout over the existing split LED sync.
    const uint8_t (*language)[4] = host_keyboard_led_state().scroll_lock ? russian : english;
    draw_glyph(6, 88, language[0]);
    draw_glyph(18, 88, language[1]);
    oled_set_cursor(0, 14);
    oled_write_P(PSTR("LYR "), false);
    oled_write_char('0' + get_highest_layer(layer_state | default_layer_state), false);
}

static void render_animation(void) {
    uint32_t phase = timer_read32() % (1000UL * ORBIT_N / ORBIT_FPS);
    uint8_t frame = phase * ORBIT_FPS / 1000;
    oled_write_raw((const char *)orbit[frame], sizeof(orbit[frame]));
}

oled_rotation_t oled_init_user(oled_rotation_t rotation) {
    return is_keyboard_left() ? SOFLE_LEFT_ROTATION : SOFLE_RIGHT_ROTATION;
}

void keyboard_post_init_user(void) {
    oled_set_brightness(is_keyboard_left() ? SOFLE_LEFT_BRIGHTNESS : SOFLE_RIGHT_BRIGHTNESS);
}

bool oled_task_user(void) {
    bool left = is_keyboard_left();
    uint32_t idle_ms = left ? SOFLE_LEFT_IDLE_MS : SOFLE_RIGHT_IDLE_MS;

    if (idle_ms && last_input_activity_elapsed() >= idle_ms) {
        oled_off();
        return false;
    }

    if (!is_oled_on()) {
        oled_on();
    }
    if (left) {
        SOFLE_LEFT_CONTENT();
    } else {
        SOFLE_RIGHT_CONTENT();
    }
    return false;
}
