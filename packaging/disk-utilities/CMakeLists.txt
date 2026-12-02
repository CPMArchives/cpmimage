# SPDX-License-Identifier: GPL-3.0-or-later
cmake_minimum_required(VERSION 3.25)
project(cpmwb_imagedisk LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
add_subdirectory("${LIBIMD_SOURCE}" libimd)
add_compile_definitions(CMAKE_VERSION_STR="0.1.1" GIT_VERSION_STR="294e9af")
if(MSVC)
  add_compile_definitions(_CRT_SECURE_NO_WARNINGS)
endif()

# Workbench local correction: upstream 294e9af unconditionally returns failure.
file(READ "${IMD_UTILS_SOURCE}/src/imdchk.c" imdchk_source)
set(broken_result "//    if ((results.checks_performed_mask & results.check_failures_mask & g_options.error_mask) != 0) {\n        final_exit_code = 1; /* At least one failure was considered an error */\n//    }\n//    else {\n//        final_exit_code = 0; /* No failures or only warnings */\n//    }")
string(FIND "${imdchk_source}" "${broken_result}" broken_position)
if(broken_position EQUAL -1)
  message(FATAL_ERROR "Expected pinned imdchk exit-status block was not found")
endif()
string(REPLACE "${broken_result}"
  "    final_exit_code = (results.check_failures_mask & g_options.error_mask) != 0;"
  imdchk_source "${imdchk_source}")
# libimd's header-only scan can seek beyond a truncated final payload.
# Validate actual bytes with its full track reader before reporting success.
set(payload_check [=[    if (!(results.check_failures_mask & (CHECK_BIT_HEADER | CHECK_BIT_COMMENT_TERM))) {
        FILE *payload_file = fopen(input_filename, "rb");
        if (!payload_file) return -1;
        if (imd_read_file_header(payload_file, NULL, NULL, 0) != 0 || imd_skip_comment_block(payload_file) != 0) {
            fclose(payload_file); return -1;
        }
        ImdTrackInfo payload_track = {0};
        int payload_status;
        while ((payload_status = imd_load_track(payload_file, &payload_track, 0)) > 0)
            imd_free_track_data(&payload_track);
        imd_free_track_data(&payload_track);
        fclose(payload_file);
        if (payload_status < 0) results.check_failures_mask |= CHECK_BIT_TRACK_READ;
    }

    /* Report results based on the returned structure */]=])
string(REPLACE "    /* Report results based on the returned structure */" "${payload_check}" imdchk_source "${imdchk_source}")
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/imdchk-workbench.c" "${imdchk_source}")

foreach(tool imda imdchk imdu imdcmp bin2imd imdv)
  if(tool STREQUAL "imdchk")
    add_executable(${tool} "${CMAKE_CURRENT_BINARY_DIR}/imdchk-workbench.c")
  else()
    add_executable(${tool} "${IMD_UTILS_SOURCE}/src/${tool}.c")
  endif()
  target_link_libraries(${tool} PRIVATE libimd)
  install(TARGETS ${tool} RUNTIME DESTINATION bin)
endforeach()
target_link_libraries(imdchk PRIVATE libimdchk)
target_link_libraries(imdv PRIVATE libimdf)
if(WIN32)
  file(GLOB console_sources "${PDCURSES_SOURCE}/pdcurses/*.c" "${PDCURSES_SOURCE}/wincon/*.c")
  add_library(imdv_curses STATIC ${console_sources})
  target_include_directories(imdv_curses PUBLIC "${PDCURSES_SOURCE}")
  target_link_libraries(imdv_curses PUBLIC winmm)
  target_link_libraries(imdv PRIVATE imdv_curses)
else()
  find_package(Curses REQUIRED)
  target_include_directories(imdv PRIVATE ${CURSES_INCLUDE_DIRS})
  target_link_libraries(imdv PRIVATE ${CURSES_LIBRARIES})
endif()
