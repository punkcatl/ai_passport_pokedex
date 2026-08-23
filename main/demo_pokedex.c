/**
 * @copyright Copyright (c) 2026
 * @file demo_pokedex.c
 * @brief 宝可梦图鉴 v15 — 列表/详情 分页 ring（精灵数量由 pokedex_slugs.h 决定）
 *
 * 资产来源：tools/gen_pokedex_assets.py 合成 RGB565
 * 资产清单：由 tools/gen_pokedex_assets_cmake.py 在 cmake configure 时写入：
 *     main/pokedex_declares.h  ← DECLARE_RGB565 按实际 embed 的符号逐个声明
 *     main/pokedex_slugs.h     ← X-Macro POKEMON_X_LIST  + POKEMON_COUNT + POKEDEX_LIST_PAGE_COUNT
 *     build/main/generated_pokedex_assets.cmake ← idf_component_register EMBED_FILES 精确列表
 *
 * 这样如果 factory bin 超 6MB，只需在 `idf.py build` 追加：
 *     idf.py build -DEXCLUDE_SLUGS="arcanine;machamp;eevee"
 * CMake 自动 discard 那 3 只的 overview/data/thumb (省 ~960KB) + 同步缩列表页；
 * demo_pokedex.c 无需手动改一行，直接 reconfigure 就编译出 12 只版本。
 *
 * 交互约定：
 *   列表页：UP/DOWN = 切选中；跨行 → 翻到对应 3/页 的背景全屏图
 *           例：idx=2(PiKACHU) DOWN → idx=3 → page_of(3)=1 → 自动切 pokedex_list_01
 *           idx=0(妙蛙种子) UP → idx=POKEMON_COUNT-1(梦幻) → page 最后一页
 *           OK = 进详情（立绘页）
 *   详情页：UP/DOWN = RING；OK = OVERVIEW ↔ DATA 循环
 *   长按 OK：详情→列表（demo 自己 back=true）；列表→主菜单（main.c 处理）
 */

#include "demo.h"
#include "lvgl.h"
#include "pokedex_declares.h"   /* 自动生成，DECLARE_RGB565 每个嵌入图一个 */
#include "pokedex_slugs.h"      /* 自动生成，POKEMON_X_LIST / POKEMON_COUNT / POKEDEX_LIST_PAGE_COUNT */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

/* ========= 图像描述符 ========= */
#define IMG240(name, sym) \
    static const lv_image_dsc_t name = { \
        .header.magic  = LV_IMAGE_HEADER_MAGIC, \
        .header.cf     = LV_COLOR_FORMAT_RGB565, \
        .header.w      = 240, .header.h = 320, \
        .header.stride = 240 * 2, \
        .data_size     = 240 * 320 * 2, \
        .data          = sym, \
    }
#define IMG80(name, sym) \
    static const lv_image_dsc_t name = { \
        .header.magic  = LV_IMAGE_HEADER_MAGIC, \
        .header.cf     = LV_COLOR_FORMAT_RGB565, \
        .header.w      = 80, .header.h = 80, \
        .header.stride = 80 * 2, \
        .data_size     = 80 * 80 * 2, \
        .data          = sym, \
    }

/* --- 单参数「大写 slug → 3 张 dsc 变量名 + 3 个 asm 符号名」宏 ---
 * 注意：这里故意不用 CAT3(a,b,c)。因为 C 预处理器对「下划线字符在参数
 * 中间参与 token pasting」的行为在不同宏嵌套层级下极易踩坑（比如
 * CAT3(BULBASAUR,_,_OVERVIEW) = BULBASAUR ## _ ## _OVERVIEW 不一定等于
 * BULBASAUR__OVERVIEW，嵌套参数展开会让中间的单个下划线与后面的粘连）。
 * 直接在每个宏里字面拼 `UP##__OVERVIEW` 是最可靠的：只有一次展开，参数
 * UP 原样代入，然后 `##__OVERVIEW` 固定粘双下划线加后缀。
 */
#define POKE_VAR_OVER(UP)      UP##__OVERVIEW
#define POKE_VAR_DATA(UP)      UP##__DATA
#define POKE_VAR_THUMB(UP)     UP##__THUMB
#define POKE_SYM_OVER(s)       pokedex_##s##_overview_rgb565
#define POKE_SYM_DATA(s)       pokedex_##s##_data_rgb565
#define POKE_SYM_THUMB(s)      pokedex_##s##_thumb_rgb565

/* phase 1: 每只精灵 3 张 IMGDESCS（static const 变量）
 *   POKEMON_X(UP=BULBASAUR, s=bulbasaur, i=0)
 *   → IMG240(BULBASAUR__OVERVIEW, pokedex_bulbasaur_overview_rgb565);
 *   → IMG240(BULBASAUR__DATA,     pokedex_bulbasaur_data_rgb565);
 *   → IMG80 (BULBASAUR__THUMB,    pokedex_bulbasaur_thumb_rgb565);
 */
#define POKEMON_X(UP, s, i)                                                         \
    IMG240(POKE_VAR_OVER(UP),  POKE_SYM_OVER(s));                                   \
    IMG240(POKE_VAR_DATA(UP),  POKE_SYM_DATA(s));                                   \
    IMG80 (POKE_VAR_THUMB(UP), POKE_SYM_THUMB(s));
POKEMON_X_LIST;
#undef POKEMON_X

/* phase 2: LIST_IMAGES[] 数组，POKEDEX_LIST_PAGE_COUNT 张 (手写 1..5 分支) */
#if   (POKEDEX_LIST_PAGE_COUNT == 1)
IMG240(LIST_00, pokedex_list_00_rgb565);
static const lv_image_dsc_t *LIST_IMAGES[] = { &LIST_00 };
#elif (POKEDEX_LIST_PAGE_COUNT == 2)
IMG240(LIST_00, pokedex_list_00_rgb565);
IMG240(LIST_01, pokedex_list_01_rgb565);
static const lv_image_dsc_t *LIST_IMAGES[] = { &LIST_00, &LIST_01 };
#elif (POKEDEX_LIST_PAGE_COUNT == 3)
IMG240(LIST_00, pokedex_list_00_rgb565);
IMG240(LIST_01, pokedex_list_01_rgb565);
IMG240(LIST_02, pokedex_list_02_rgb565);
static const lv_image_dsc_t *LIST_IMAGES[] = { &LIST_00, &LIST_01, &LIST_02 };
#elif (POKEDEX_LIST_PAGE_COUNT == 4)
IMG240(LIST_00, pokedex_list_00_rgb565);
IMG240(LIST_01, pokedex_list_01_rgb565);
IMG240(LIST_02, pokedex_list_02_rgb565);
IMG240(LIST_03, pokedex_list_03_rgb565);
static const lv_image_dsc_t *LIST_IMAGES[] = { &LIST_00, &LIST_01, &LIST_02, &LIST_03 };
#elif (POKEDEX_LIST_PAGE_COUNT == 5)
IMG240(LIST_00, pokedex_list_00_rgb565);
IMG240(LIST_01, pokedex_list_01_rgb565);
IMG240(LIST_02, pokedex_list_02_rgb565);
IMG240(LIST_03, pokedex_list_03_rgb565);
IMG240(LIST_04, pokedex_list_04_rgb565);
static const lv_image_dsc_t *LIST_IMAGES[] = { &LIST_00, &LIST_01, &LIST_02, &LIST_03, &LIST_04 };
#else
# error "POKEDEX_LIST_PAGE_COUNT > 5 not supported. Add branches."
#endif

/* phase 3: POKEMONS[] 表（pokemon_t）*/
typedef enum {
    PAGE_OVERVIEW = 0,
    PAGE_DATA,
    PAGE_COUNT,
} pokedex_page_t;

typedef struct {
    const char *slug;
    const lv_image_dsc_t *overview;
    const lv_image_dsc_t *data;
    const lv_image_dsc_t *thumb;
} pokemon_t;

#define POKEMON_X(UP, s, _i)                                \
    {                                                       \
        .slug     = #s,                                     \
        .overview = &POKE_VAR_OVER(UP),                     \
        .data     = &POKE_VAR_DATA(UP),                     \
        .thumb    = &POKE_VAR_THUMB(UP),                    \
    },
static const pokemon_t POKEMONS[] = { POKEMON_X_LIST };
#undef POKEMON_X

/* ========= Demo local state ========= */
typedef enum { VIEW_LIST = 0, VIEW_DETAIL } pokedex_view_t;

static pokedex_view_t s_view;
static int           s_selected;         /* ring 0..POKEMON_COUNT-1 */
static pokedex_page_t s_page;            /* detail view 当前页 */

static lv_obj_t *s_scr;
static lv_obj_t *s_image;                          /* full-screen image */
static lv_obj_t *s_list_cards[POKEMONS_PER_PAGE];  /* 高亮框=每页 3 只 */

/* ========= 辅助：选中 idx → 页号 + 页内位置 ========= */
static inline int page_of(int idx) { return idx / POKEMONS_PER_PAGE; }
static inline int row_of (int idx) { return idx % POKEMONS_PER_PAGE; }

/* ========= Detail view ========= */
static void show_detail(void) {
    const pokemon_t *pm = &POKEMONS[s_selected];
    const lv_image_dsc_t *src = (s_page == PAGE_DATA) ? pm->data : pm->overview;
    lv_image_set_src(s_image, src);
}

/* ========= List view: 高亮刷新 ========= */
/*
 * 卡片坐标对齐（和 gen_pokedex_assets.py make_page_list() 同步）：
 *   Python:  card_x=24 card_y0=54 card_w=192 card_h=66 card_gap=13
 *   高亮框：外扩 2px，圆角=10
 *     → x=22, y = (54 + i*(66+13)) - 2  = 52 + i*79
 *     → w=196, h = 66+4 = 70
 */
#define LIST_CARD_X   22
#define LIST_CARD_Y0  (54 - 2)
#define LIST_CARD_W   196
#define LIST_CARD_H   70
#define LIST_CARD_STEP (66 + 13)   /* 每行步长 = 卡高 + 间隙 */

static void list_refresh(void) {
    /* 1) 当前 idx 所在的列表页背景图 */
    int page = page_of(s_selected);
    lv_image_set_src(s_image, LIST_IMAGES[page]);

    /* 2) 当前页 3 张卡片，只有 row_of(s_selected) 那一张 3px 黄边框 */
    int selected_row = row_of(s_selected);
    for (int i = 0; i < POKEMONS_PER_PAGE; ++i) {
        bool on = (i == selected_row);
        lv_obj_set_style_border_color(s_list_cards[i],
            on ? lv_color_hex(0xFFD640) : lv_color_hex(0x000000), 0);
        lv_obj_set_style_border_width(s_list_cards[i], on ? 3 : 0, 0);
        if (on) lv_obj_move_foreground(s_list_cards[i]);
    }
}

static void build_list_view(void) {
    s_image = lv_image_create(s_scr);
    lv_obj_set_pos(s_image, 0, 0);

    for (int i = 0; i < POKEMONS_PER_PAGE; ++i) {
        int y = LIST_CARD_Y0 + i * LIST_CARD_STEP;
        lv_obj_t *card = lv_obj_create(s_scr);
        lv_obj_remove_flag(card, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_set_pos(card, LIST_CARD_X, y);
        lv_obj_set_size(card, LIST_CARD_W, LIST_CARD_H);
        lv_obj_set_style_bg_opa(card, LV_OPA_0, 0);
        lv_obj_set_style_border_opa(card, LV_OPA_COVER, 0);
        lv_obj_set_style_border_color(card, lv_color_hex(0x000000), 0);
        lv_obj_set_style_border_width(card, 0, 0);
        lv_obj_set_style_radius(card, 10, 0);
        lv_obj_set_style_pad_all(card, 0, 0);
        s_list_cards[i] = card;
    }
    list_refresh();
}

/* ========= Entry / Exit ========= */
void demo_pokedex_enter(void) {
    s_view     = VIEW_LIST;
    s_selected = 0;
    s_page     = PAGE_OVERVIEW;

    s_scr = lv_obj_create(NULL);
    lv_obj_remove_flag(s_scr, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_bg_color(s_scr, lv_color_hex(0x000000), 0);
    lv_obj_set_style_border_width(s_scr, 0, 0);
    lv_obj_set_style_pad_all(s_scr, 0, 0);

    build_list_view();
    lv_screen_load(s_scr);
}

void demo_pokedex_exit(void) {
    if (s_scr != NULL) {
        lv_obj_delete(s_scr);
        s_scr = NULL;
        s_image = NULL;
        for (int i = 0; i < POKEMONS_PER_PAGE; ++i) s_list_cards[i] = NULL;
    }
}

static void goto_view(pokedex_view_t v) {
    if (v == s_view) return;
    lv_obj_clean(s_scr);
    s_image = NULL;
    for (int i = 0; i < POKEMONS_PER_PAGE; ++i) s_list_cards[i] = NULL;
    if (v == VIEW_LIST) {
        build_list_view();
    } else {
        s_image = lv_image_create(s_scr);
        lv_obj_set_pos(s_image, 0, 0);
        show_detail();
    }
    s_view = v;
}

/* ========= Keypress dispatch ========= */
static void ring_modify_selected(int delta) {
    int next = s_selected + delta;
    while (next < 0) next += POKEMON_COUNT;
    while (next >= POKEMON_COUNT) next -= POKEMON_COUNT;
    s_selected = next;
}

void demo_pokedex_key(bsp_btn_t btn, bsp_btn_ev_t ev) {
    if (ev != BSP_BTN_CLICK) return;

    if (s_view == VIEW_LIST) {
        if (btn == BSP_BTN_UP) {
            ring_modify_selected(-1);
            list_refresh();
        } else if (btn == BSP_BTN_DOWN) {
            ring_modify_selected(+1);
            list_refresh();
        } else if (btn == BSP_BTN_OK) {
            s_page = PAGE_OVERVIEW;
            goto_view(VIEW_DETAIL);
        }
    } else { /* VIEW_DETAIL */
        if (btn == BSP_BTN_UP) {
            ring_modify_selected(-1);
            show_detail();
        } else if (btn == BSP_BTN_DOWN) {
            ring_modify_selected(+1);
            show_detail();
        } else if (btn == BSP_BTN_OK) {
            s_page = (pokedex_page_t)((s_page + 1) % PAGE_COUNT);
            show_detail();
        }
    }
}

/* ========= 返回钩子：main.c OK LONG 先调用 ========= */
bool demo_pokedex_back(void) {
    if (s_view == VIEW_DETAIL) {
        goto_view(VIEW_LIST);
        return true;
    }
    return false;
}
