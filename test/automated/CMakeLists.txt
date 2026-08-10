add_executable(aegisforge_pm_tiny_smoke smoke.cpp)
add_test(NAME aegisforge_pm_tiny_smoke COMMAND aegisforge_pm_tiny_smoke)

add_executable(aegisforge_string_utils_test string_utils_test.cpp
        ../../src/string_utils.cpp)
add_test(NAME aegisforge_string_utils_test COMMAND aegisforge_string_utils_test)
