#include "../../src/string_utils.h"

#include <iostream>
#include <string>
#include <tuple>

namespace {

int failures = 0;

void check(bool condition, const std::string &message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << std::endl;
        ++failures;
    }
}

void check_splitext(const std::string &input,
                    const std::string &expected_name,
                    const std::string &expected_ext) {
    std::string name, ext;
    std::tie(name, ext) = mgr::utils::splitext(input);
    check(name == expected_name,
          "splitext(\"" + input + "\") name: got \"" + name +
              "\", expected \"" + expected_name + "\"");
    check(ext == expected_ext,
          "splitext(\"" + input + "\") ext: got \"" + ext +
              "\", expected \"" + expected_ext + "\"");
}

}  // namespace

int main() {
    check_splitext("archive.tar.gz", "archive.tar", ".gz");
    check_splitext(".profile", ".profile", "");
    check_splitext("name_without_extension", "name_without_extension", "");
    check_splitext("trailing_dot.", "trailing_dot", ".");
    check_splitext("...", "...", "");
    check_splitext("", "", "");
    check_splitext(".", ".", "");

    if (failures != 0) {
        std::cerr << failures << " test(s) failed" << std::endl;
        return 1;
    }
    std::cout << "All splitext tests passed" << std::endl;
    return 0;
}
