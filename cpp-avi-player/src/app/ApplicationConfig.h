#pragma once

#include <string_view>

namespace avi_player::app {

struct ApplicationConfig {
    bool preferQtUi = true;
    bool preferFfmpegDecoder = true;

    [[nodiscard]] static constexpr std::string_view appName() noexcept {
        return "cpp_avi_player";
    }
};

}  // namespace avi_player::app