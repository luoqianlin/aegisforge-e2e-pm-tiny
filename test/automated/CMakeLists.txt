add_executable(aegisforge_pm_tiny_smoke smoke.cpp)
add_test(NAME aegisforge_pm_tiny_smoke COMMAND aegisforge_pm_tiny_smoke)
add_executable(string_utils_test string_utils_test.cpp ../../src/string_utils.cpp)
add_test(NAME string_utils_test COMMAND string_utils_test)

# End-to-end integration test for the pm_tiny daemon and pm CLI.
# Linux-only: uses /proc, Unix domain sockets, and os.readlink on /proc/<pid>/exe.
if (CMAKE_SYSTEM_NAME STREQUAL "Linux")
    find_package(Python3 COMPONENTS Interpreter)
    if (Python3_FOUND)
        # Dedicated worker executable used only by the pm_tiny integration test.
        add_executable(aegisforge_pm_tiny_integration_worker integration_worker.cpp)
        add_test(
            NAME aegisforge_pm_tiny_integration_test
            COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/integration_test.py
        )
        set_tests_properties(aegisforge_pm_tiny_integration_test PROPERTIES
            RUN_SERIAL TRUE
            TIMEOUT 90
        )
    else ()
        message(WARNING "Python3 not found; skipping aegisforge_pm_tiny_integration_test")
    endif ()
else ()
    message(STATUS "Skipping aegisforge_pm_tiny_integration_test on non-Linux platform")
endif ()
