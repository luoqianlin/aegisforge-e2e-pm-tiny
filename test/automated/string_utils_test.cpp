#include "../../src/string_utils.h"

#include <cassert>
#include <string>
#include <tuple>

int main() {
    // archive.tar.gz -> name="archive.tar", ext=".gz"
    {
        auto result = mgr::utils::splitext("archive.tar.gz");
        assert(std::get<0>(result) == "archive.tar");
        assert(std::get<1>(result) == ".gz");
    }

    // .profile -> name=".profile", ext=""
    {
        auto result = mgr::utils::splitext(".profile");
        assert(std::get<0>(result) == ".profile");
        assert(std::get<1>(result) == "");
    }

    // name without an extension -> name unchanged, ext=""
    {
        auto result = mgr::utils::splitext("hello");
        assert(std::get<0>(result) == "hello");
        assert(std::get<1>(result) == "");
    }

    // trailing dot -> name="file", ext="."
    {
        auto result = mgr::utils::splitext("file.");
        assert(std::get<0>(result) == "file");
        assert(std::get<1>(result) == ".");
    }

    // name made only of dots -> name unchanged, ext=""
    {
        auto result = mgr::utils::splitext("...");
        assert(std::get<0>(result) == "...");
        assert(std::get<1>(result) == "");
    }

    return 0;
}
