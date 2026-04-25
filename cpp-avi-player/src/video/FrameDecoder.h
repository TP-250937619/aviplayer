#pragma once

#include <filesystem>
#include <string>

#include "core/TimelineState.h"

namespace avi_player::video {

class FrameDecoder {
public:
    virtual ~FrameDecoder() = default;

    virtual bool open(const std::filesystem::path& sourcePath) = 0;
    [[nodiscard]] virtual core::TimelineState timeline() const = 0;
    [[nodiscard]] virtual std::string backendName() const = 0;
};

}  // namespace avi_player::video