/**
 * @copyright Copyright (c) 2026
 * @file demo_pokedex.c
 * @brief 动漫风格宝可梦图鉴示例（皮卡丘）
 * @author author@example.com
 * @date 2026-08-23
 */

#include "demo.h"

#include "lvgl.h"

#include <stdint.h>

#define FRAME_WIDTH 240
#define FRAME_HEIGHT 320
#define FRAME_STRIDE (FRAME_WIDTH * 2)
#define FRAME_BYTES (FRAME_STRIDE * FRAME_HEIGHT)

extern const uint8_t s_pokedex_overview[] asm(
    "_binary_pokedex_pikachu_overview_rgb565_start");
extern const uint8_t s_pokedex_data[] asm(
    "_binary_pokedex_pikachu_data_rgb565_start");

typedef enum {
  POKEDEX_PAGE_OVERVIEW = 0,
  POKEDEX_PAGE_DATA,
  POKEDEX_PAGE_COUNT,
} pokedex_page_t;

static const lv_image_dsc_t OVERVIEW_IMAGE = {
    .header.magic = LV_IMAGE_HEADER_MAGIC,
    .header.cf = LV_COLOR_FORMAT_RGB565,
    .header.flags = 0,
    .header.w = FRAME_WIDTH,
    .header.h = FRAME_HEIGHT,
    .header.stride = FRAME_STRIDE,
    .data_size = FRAME_BYTES,
    .data = s_pokedex_overview,
};

static const lv_image_dsc_t DATA_IMAGE = {
    .header.magic = LV_IMAGE_HEADER_MAGIC,
    .header.cf = LV_COLOR_FORMAT_RGB565,
    .header.flags = 0,
    .header.w = FRAME_WIDTH,
    .header.h = FRAME_HEIGHT,
    .header.stride = FRAME_STRIDE,
    .data_size = FRAME_BYTES,
    .data = s_pokedex_data,
};

static const lv_image_dsc_t *PAGE_IMAGES[POKEDEX_PAGE_COUNT] = {
    &OVERVIEW_IMAGE,
    &DATA_IMAGE,
};

static lv_obj_t *s_scr;
static lv_obj_t *s_image;
static pokedex_page_t s_page;

static void show_page(pokedex_page_t page) {
  if (page >= POKEDEX_PAGE_COUNT) {
    return;
  }
  s_page = page;
  lv_image_set_src(s_image, PAGE_IMAGES[s_page]);
}

void demo_pokedex_enter(void) {
  s_page = POKEDEX_PAGE_OVERVIEW;

  s_scr = lv_obj_create(NULL);
  lv_obj_remove_flag(s_scr, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_style_bg_color(s_scr, lv_color_hex(0x000000), 0);
  lv_obj_set_style_border_width(s_scr, 0, 0);
  lv_obj_set_style_pad_all(s_scr, 0, 0);

  s_image = lv_image_create(s_scr);
  lv_obj_set_pos(s_image, 0, 0);
  show_page(POKEDEX_PAGE_OVERVIEW);

  lv_screen_load(s_scr);
}

void demo_pokedex_exit(void) {
  if (s_scr != NULL) {
    lv_obj_delete(s_scr);
    s_scr = NULL;
    s_image = NULL;
  }
}

void demo_pokedex_key(bsp_btn_t btn, bsp_btn_ev_t ev) {
  if (ev != BSP_BTN_CLICK) {
    return;
  }
  if (btn == BSP_BTN_DOWN) {
    show_page(POKEDEX_PAGE_DATA);
  } else if (btn == BSP_BTN_UP) {
    show_page(POKEDEX_PAGE_OVERVIEW);
  } else if (btn == BSP_BTN_OK) {
    /* 短按确定：在两页间切换 */
    show_page((pokedex_page_t)((s_page + 1) % POKEDEX_PAGE_COUNT));
  }
}
