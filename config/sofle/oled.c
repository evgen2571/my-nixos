// SPDX-License-Identifier: GPL-2.0-or-later
#include QMK_KEYBOARD_H

static void render_status(void) {
    oled_write_P(PSTR("SOFLE\n"), false);
    oled_write_P(PSTR("L "), false);
    oled_write(get_u8_str(get_highest_layer(layer_state | default_layer_state), ' '), false);
    oled_write_P(PSTR("\nW "), false);
    oled_write(get_u8_str(get_current_wpm(), ' '), false);
    oled_write_P(PSTR("\nCAPS\n"), host_keyboard_led_state().caps_lock);
}

static void render_animation(void) {
    static const char frames[][6] PROGMEM = {"*    ", " *   ", "  *  ", "   * ", "    *", "   * ", "  *  ", " *   "};
    uint8_t frame = (timer_read32() / SOFLE_FRAME_MS) % ARRAY_SIZE(frames);
    oled_write_P(PSTR("SOFLE\n"), false);
    oled_write_P(frames[frame], false);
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
