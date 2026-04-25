#pragma once

#include <cstdint>

namespace avi_player::core {

struct TimelineState {
    std::int64_t currentFrame = 0;
    std::int64_t totalFrames = 0;
    double fps = 0.0;

    [[nodiscard]] bool isValid() const {
        return totalFrames > 0 && fps > 0.0;
    }
};

}  // namespace avi_player::core