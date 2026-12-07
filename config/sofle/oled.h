
// SPDX-License-Identifier: GPL-2.0-or-later
// QMK's dirty-buffer timeout treats animation as activity. Use input activity below.
#define OLED_TIMEOUT 0
#define OLED_UPDATE_INTERVAL 40
#define OLED_FONT_START 32
#define OLED_FONT_END 126
#define SPLIT_ACTIVITY_ENABLE
#define SPLIT_WPM_ENABLE
#define SPLIT_LAYER_STATE_ENABLE
#define SPLIT_LED_STATE_ENABLE

#define SOFLE_LEFT_ROTATION OLED_ROTATION_270
#define SOFLE_RIGHT_ROTATION OLED_ROTATION_0
#define SOFLE_LEFT_BRIGHTNESS 110
#define SOFLE_RIGHT_BRIGHTNESS 85
#define SOFLE_LEFT_IDLE_MS 60000UL
#define SOFLE_RIGHT_IDLE_MS 60000UL

#define SOFLE_LEFT_CONTENT render_status
#define SOFLE_RIGHT_CONTENT render_animation
#define SOFLE_FRAME_MS 200
