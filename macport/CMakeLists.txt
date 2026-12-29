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

# --- Generated gameplay overlays ogre4_02..12 (all load at 0x62b300) ---
set(YAKUZA_OGRE4_TARGETS)
foreach(OVL_ID 02 03 04 05 06 07 08 09 10 11 12)
    set(OVL_GEN_DIR "${YAKUZA_GEN_DIR}/ovl_ogre4_${OVL_ID}")

    file(GLOB OVL_SOURCES CONFIGURE_DEPENDS "${OVL_GEN_DIR}/*.cpp")
    set(OVL_REG "${OVL_GEN_DIR}/register_ovl_ogre4_${OVL_ID}.cpp")
    list(REMOVE_ITEM OVL_SOURCES "${OVL_REG}")
    add_library(yakuza_ovl_ogre4_${OVL_ID} STATIC ${OVL_SOURCES})
    set_target_properties(yakuza_ovl_ogre4_${OVL_ID} PROPERTIES
        UNITY_BUILD ON
        UNITY_BUILD_BATCH_SIZE 512
    )
    target_include_directories(yakuza_ovl_ogre4_${OVL_ID} PRIVATE
        "${OVL_GEN_DIR}"
        "${URBAN_ROOT}/runtime/ps2xRuntime/include"
    )
    target_compile_options(yakuza_ovl_ogre4_${OVL_ID} PRIVATE -O1 -w -g0)
    target_link_libraries(yakuza_ovl_ogre4_${OVL_ID} PRIVATE ps2_runtime)

    add_library(yakuza_ovl_ogre4_${OVL_ID}_reg STATIC "${OVL_REG}")
    target_include_directories(yakuza_ovl_ogre4_${OVL_ID}_reg PRIVATE
        "${OVL_GEN_DIR}"
        "${URBAN_ROOT}/runtime/ps2xRuntime/include"
    )
    target_compile_options(yakuza_ovl_ogre4_${OVL_ID}_reg PRIVATE -O0 -w -g0)
    target_link_libraries(yakuza_ovl_ogre4_${OVL_ID}_reg PRIVATE ps2_runtime)

    set(OVL_GAPS_DIR "${YAKUZA_GEN_DIR}/ovl_ogre4_${OVL_ID}_gaps")
    file(GLOB OVL_GAPS_SOURCES CONFIGURE_DEPENDS "${OVL_GAPS_DIR}/*.cpp")
    add_library(yakuza_ovl_ogre4_${OVL_ID}_gaps STATIC ${OVL_GAPS_SOURCES})
    set_target_properties(yakuza_ovl_ogre4_${OVL_ID}_gaps PROPERTIES
        UNITY_BUILD ON
        UNITY_BUILD_BATCH_SIZE 256
    )
    target_include_directories(yakuza_ovl_ogre4_${OVL_ID}_gaps PRIVATE
        "${OVL_GAPS_DIR}"
        "${URBAN_ROOT}/runtime/ps2xRuntime/include"
    )
    target_compile_options(yakuza_ovl_ogre4_${OVL_ID}_gaps PRIVATE -O1 -w -g0)
    target_link_libraries(yakuza_ovl_ogre4_${OVL_ID}_gaps PRIVATE ps2_runtime)

    list(APPEND YAKUZA_OGRE4_TARGETS
        yakuza_ovl_ogre4_${OVL_ID}
        yakuza_ovl_ogre4_${OVL_ID}_reg
        yakuza_ovl_ogre4_${OVL_ID}_gaps
    )
endforeach()

# --- Yakuza executable ---
add_executable(Yakuza
    main.cpp
    overlay_switcher.cpp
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
    ${YAKUZA_OGRE4_TARGETS}
    pcsx2gs_api
)
add_dependencies(Yakuza pcsx2gs)

set_target_properties(Yakuza PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
)
