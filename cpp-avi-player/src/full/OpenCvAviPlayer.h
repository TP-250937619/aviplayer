#pragma once

#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace avi_player::full {

class OpenCvAviPlayer {
public:
    int run(const std::vector<std::filesystem::path>& sourcePaths);
};

}  // namespace avi_player::full
