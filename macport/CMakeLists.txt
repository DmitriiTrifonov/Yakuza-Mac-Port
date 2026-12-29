cmake_minimum_required(VERSION 3.21)

project(YakuzaMacPort LANGUAGES C CXX)

if(APPLE)
    enable_language(OBJC)
    enable_language(OBJCXX)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

get_filename_component(YAKUZA_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/.." ABSOLUTE)
set(URBAN_ROOT "${YAKUZA_ROOT}/thirdparty/urban-reign-macos")
set(YAKUZA_GEN_DIR "${YAKUZA_ROOT}/build/usa/gen" CACHE PATH "Directory holding generated Yakuza C++")

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE RelWithDebInfo CACHE STRING "Build type" FORCE)
endif()

# Match PS2Recomp / urban-reign-macos ARM64 code model.
add_compile_options(-fno-strict-aliasing -fwrapv -ffp-contract=off)
add_compile_definitions(USE_SSE2NEON=1)
include_directories("${URBAN_ROOT}/thirdparty/sse2neon")

set(CMAKE_BUILD_RPATH "@loader_path")
set(CMAKE_INSTALL_RPATH "@loader_path")

set(URBAN_BUILD_RECOMP OFF CACHE BOOL "" FORCE)
set(URBAN_BUILD_TOOLS OFF CACHE BOOL "" FORCE)
set(PS2X_ENABLE_DEBUG_UI OFF CACHE BOOL "" FORCE)
set(PS2X_ENABLE_FFMPEG OFF CACHE BOOL "" FORCE)
set(PS2X_ENABLE_AGRESSIVE_LOGS OFF CACHE BOOL "" FORCE)
set(PS2X_ENABLE_SCCACHE OFF CACHE BOOL "" FORCE)

add_subdirectory("${URBAN_ROOT}/runtime" "${CMAKE_BINARY_DIR}/runtime" EXCLUDE_FROM_ALL)
add_subdirectory("${URBAN_ROOT}/thirdparty/pcsx2-gs" "${CMAKE_BINARY_DIR}/pcsx2-gs" EXCLUDE_FROM_ALL)
target_link_libraries(ps2_runtime PRIVATE pcsx2gs_api)

# --- Generated boot ELF (SLUS_213.48) ---
file(GLOB YAKUZA_MAIN_SOURCES CONFIGURE_DEPENDS "${YAKUZA_GEN_DIR}/main/*.cpp")
add_library(yakuza_main_code STATIC ${YAKUZA_MAIN_SOURCES})
set_target_properties(yakuza_main_code PROPERTIES
    UNITY_BUILD ON
    UNITY_BUILD_BATCH_SIZE 256
)
target_include_directories(yakuza_main_code PRIVATE
    "${YAKUZA_GEN_DIR}/main"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_main_code PRIVATE -O1 -w -g0)
target_link_libraries(yakuza_main_code PRIVATE ps2_runtime)

# --- Generated MAIN.BIN (ovl_main) ---
file(GLOB YAKUZA_OVL_MAIN_SOURCES CONFIGURE_DEPENDS "${YAKUZA_GEN_DIR}/ovl_main/*.cpp")
add_library(yakuza_ovl_main_code STATIC ${YAKUZA_OVL_MAIN_SOURCES})
set_target_properties(yakuza_ovl_main_code PROPERTIES
    UNITY_BUILD ON
    UNITY_BUILD_BATCH_SIZE 512
)
target_include_directories(yakuza_ovl_main_code PRIVATE
    "${YAKUZA_GEN_DIR}/ovl_main"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_ovl_main_code PRIVATE -O1 -w -g0)
target_link_libraries(yakuza_ovl_main_code PRIVATE ps2_runtime)

# --- Generated MAIN.BIN gaps (tiny functions omitted from yakuza.ovl_main.csv) ---
file(GLOB YAKUZA_OVL_MAIN_GAPS_SOURCES CONFIGURE_DEPENDS "${YAKUZA_GEN_DIR}/ovl_main_gaps/*.cpp")
add_library(yakuza_ovl_main_gaps STATIC ${YAKUZA_OVL_MAIN_GAPS_SOURCES})
set_target_properties(yakuza_ovl_main_gaps PROPERTIES
    UNITY_BUILD ON
    UNITY_BUILD_BATCH_SIZE 256
)
target_include_directories(yakuza_ovl_main_gaps PRIVATE
    "${YAKUZA_GEN_DIR}/ovl_main_gaps"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_ovl_main_gaps PRIVATE -O1 -w -g0)
target_link_libraries(yakuza_ovl_main_gaps PRIVATE ps2_runtime)

# --- Generated first gameplay overlay (ogre4_02.bin at 0x62b300) ---
file(GLOB YAKUZA_OVL_OGRE4_02_SOURCES CONFIGURE_DEPENDS "${YAKUZA_GEN_DIR}/ovl_ogre4_02/*.cpp")
set(YAKUZA_OVL_OGRE4_02_REG "${YAKUZA_GEN_DIR}/ovl_ogre4_02/register_ovl_ogre4_02.cpp")
list(REMOVE_ITEM YAKUZA_OVL_OGRE4_02_SOURCES "${YAKUZA_OVL_OGRE4_02_REG}")
add_library(yakuza_ovl_ogre4_02 STATIC ${YAKUZA_OVL_OGRE4_02_SOURCES})
set_target_properties(yakuza_ovl_ogre4_02 PROPERTIES
    UNITY_BUILD ON
    UNITY_BUILD_BATCH_SIZE 512
)
target_include_directories(yakuza_ovl_ogre4_02 PRIVATE
    "${YAKUZA_GEN_DIR}/ovl_ogre4_02"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_ovl_ogre4_02 PRIVATE -O1 -w -g0)
target_link_libraries(yakuza_ovl_ogre4_02 PRIVATE ps2_runtime)

add_library(yakuza_ovl_ogre4_02_reg STATIC "${YAKUZA_OVL_OGRE4_02_REG}")
target_include_directories(yakuza_ovl_ogre4_02_reg PRIVATE
    "${YAKUZA_GEN_DIR}/ovl_ogre4_02"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_ovl_ogre4_02_reg PRIVATE -O0 -w -g0)
target_link_libraries(yakuza_ovl_ogre4_02_reg PRIVATE ps2_runtime)

# --- Generated ogre4_02 gaps ---
file(GLOB YAKUZA_OVL_OGRE4_02_GAPS_SOURCES CONFIGURE_DEPENDS "${YAKUZA_GEN_DIR}/ovl_ogre4_02_gaps/*.cpp")
add_library(yakuza_ovl_ogre4_02_gaps STATIC ${YAKUZA_OVL_OGRE4_02_GAPS_SOURCES})
set_target_properties(yakuza_ovl_ogre4_02_gaps PROPERTIES
    UNITY_BUILD ON
    UNITY_BUILD_BATCH_SIZE 256
)
target_include_directories(yakuza_ovl_ogre4_02_gaps PRIVATE
    "${YAKUZA_GEN_DIR}/ovl_ogre4_02_gaps"
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_compile_options(yakuza_ovl_ogre4_02_gaps PRIVATE -O1 -w -g0)
target_link_libraries(yakuza_ovl_ogre4_02_gaps PRIVATE ps2_runtime)

# --- Yakuza executable ---
add_executable(Yakuza
    main.cpp
    yakuza_table.cpp
    "${YAKUZA_ROOT}/build/usa/main_resumes.cpp"
    "${YAKUZA_ROOT}/build/usa/ovl_main_resumes.cpp"
)
target_include_directories(Yakuza PRIVATE
    "${URBAN_ROOT}/runtime/ps2xRuntime/include"
)
target_link_libraries(Yakuza PRIVATE
    ps2_runtime
    yakuza_main_code
    yakuza_ovl_main_code
    yakuza_ovl_main_gaps
    yakuza_ovl_ogre4_02
    yakuza_ovl_ogre4_02_reg
    yakuza_ovl_ogre4_02_gaps
    pcsx2gs_api
)
add_dependencies(Yakuza pcsx2gs)

set_target_properties(Yakuza PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
)
