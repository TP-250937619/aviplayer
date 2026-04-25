#pragma once

#include <filesystem>
#include <string>

#include "video/FrameDecoder.h"

namespace avi_player::video {

class FfmpegFrameDecoder final : public FrameDecoder {
public:
    bool open(const std::filesystem::path& sourcePath) override;
    [[nodiscard]] core::TimelineState timeline() const override;
    [[nodiscard]] std::string backendName() const override;

private:
    std::filesystem::path sourcePath_;
    core::TimelineState timeline_;
};

}  // namespace avi_player::video