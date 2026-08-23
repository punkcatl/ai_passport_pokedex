# 不使用 CMake 的 file(GLOB)：ESP-IDF 在 requirement-scan 阶段对 glob 的
# CWD / 变量展开不稳定，会导致我们新加的 50 张图片偶发漏掉。
#
# 我们在 configure 开始前调用 gen_pokedex_assets_cmake.py 生成
# "generated_pokedex_assets.cmake"，里面是一个精确的 list(POKEDEX_ASSETS ...)，
# 每只精灵 / 每张列表屏一条。然后 idf_component_register EMBED_FILES 就用这个 list。
#
# - 脚本每次都会对比 assets/pokedex_*.rgb565 的真实文件名，不一致就重写；
# - 支持 EXCLUDE_SLUGS: 以分号分隔的 slug 列表，从 embed 中剔除对应精灵 3 张
#   (overview/data/thumb)，如果 build 后 bin 超过 factory 6MB，可用来一键减容。
#   例: -DEXCLUDE_SLUGS="arcanine;machamp;eevee"  (用户指定的「如果超了就删的 3 只」)
if(NOT DEFINED EXCLUDE_SLUGS)
  set(EXCLUDE_SLUGS "" CACHE STRING "Semicolon list of pokemon slugs to exclude from embed (省 320KB / 只)")
endif()

# 关键：ESP-IDF 在 requirement-scan 阶段调用 component_get_requirements.cmake 时，
# 会把 CMAKE_CURRENT_SOURCE_DIR 设置成 <PROJECT>/build（即 build 目录），而不是
# 真正的 <PROJECT>/main — 这就是我们之前 glob / 路径错位的根本原因。
# CMAKE_CURRENT_LIST_FILE 永远指向"当前正在解析的这个 .cmake 文件本身"的
# 绝对路径（<PROJECT>/main/CMakeLists.txt），所以用它做 anchor 在任何阶段都稳定。
get_filename_component(_THIS_DIR "${CMAKE_CURRENT_LIST_FILE}" DIRECTORY)
get_filename_component(_ROOT_DIR "${_THIS_DIR}/.." ABSOLUTE)

find_package(Python REQUIRED)
set(_GEN_SCRIPT     "${_ROOT_DIR}/tools/gen_pokedex_assets_cmake.py")
set(_GEN_META       "${_ROOT_DIR}/assets/pokedex/source/_pokemons_15_meta.json")
set(_GEN_ASSETS     "${_THIS_DIR}/assets")
set(_GEN_OUT_CMAKE  "${CMAKE_CURRENT_BINARY_DIR}/generated_pokedex_assets.cmake")

execute_process(
  COMMAND ${Python_EXECUTABLE} ${_GEN_SCRIPT}
    --assets-dir       "${_GEN_ASSETS}"
    --assets-out       ${_GEN_OUT_CMAKE}
    --c-includes-dir   "${_THIS_DIR}"
    --meta-json        ${_GEN_META}
    --exclude          "${EXCLUDE_SLUGS}"
  RESULT_VARIABLE _gen_rc
  OUTPUT_VARIABLE _gen_out
  ERROR_VARIABLE  _gen_err
)
if(NOT _gen_rc EQUAL 0)
  message(FATAL_ERROR "gen_pokedex_assets_cmake.py failed:\n${_gen_out}\n${_gen_err}\n"
                      "(did you run tools/gen_pokedex_assets.py to create *.rgb565 in main/assets/?)")
endif()
message(STATUS "${_gen_out}")
include(${_GEN_OUT_CMAKE})

idf_component_register(
    SRCS "main.c"
         "ui_pixel.c"
         "ui_pixel_math.c"
         "demo_display.c"
         "demo_button.c"
         "demo_audio.c"
         "demo_battery.c"
         "demo_pokedex.c"
    INCLUDE_DIRS "."
    REQUIRES bsp
    EMBED_FILES ${POKEDEX_ASSETS}
)
