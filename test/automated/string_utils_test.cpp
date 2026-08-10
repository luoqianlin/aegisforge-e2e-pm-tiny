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

void test_splitext(const std::string &input,
                   const std::string &expected_name,
                   const std::string &expected_ext) {
    std::string name, ext;
    std::tie(name, ext) = mgr::utils::splitext(input);
    check(name == expected_name, "splitext(\"" + input + "\") name: got \"" +
                                     name + "\", expected \"" + expected_name + "\"");
    check(ext == expected_ext, "splitext(\"" + input + "\") ext: got \"" +
                                   ext + "\", expected \"" + expected_ext + "\"");
}

}  // namespace

int main() {
    test_splitext("archive.tar.gz", "archive.tar", ".gz");
    test_splitext("path/to/archive.tar.gz", "path/to/archive.tar", ".gz");
    test_splitext(".profile", ".profile", "");
    test_splitext("file.name.txt", "file.name", ".txt");
    test_splitext("a.b.c.d", "a.b.c", ".d");
    test_splitext("..hidden", "..hidden", "");
    test_splitext("noextension", "noextension", "");
    test_splitext("trailing.", "trailing", ".");
    test_splitext("...", "...", "");
    test_splitext("", "", "");
    test_splitext(".", ".", "");

    if (failures != 0) {
        std::cerr << failures << " test(s) failed" << std::endl;
        return 1;
    }
    std::cout << "All string_utils tests passed" << std::endl;
    return 0;
}
