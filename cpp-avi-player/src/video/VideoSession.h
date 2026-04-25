#pragma once

#include <filesystem>
#include <memory>
#include <string>

#include "core/TimelineState.h"

namespace avi_player::video {

class FrameDecoder;

}

namespace avi_player::video {

class VideoSession {
public:
    explicit VideoSession(std::filesystem::path sourcePath);

    [[nodiscard]] const std::filesystem::path& sourcePath() const noexcept;
    [[nodiscard]] const std::string& displayName() const noexcept;

    void setTimeline(core::TimelineState timeline) noexcept;
    [[nodiscard]] const core::TimelineState& timeline() const noexcept;

    void attachDecoder(std::shared_ptr<FrameDecoder> decoder) noexcept;
    [[nodiscard]] const std::shared_ptr<FrameDecoder>& decoder() const noexcept;
    [[nodiscard]] std::string backendName() const;

    void seekToFrame(std::int64_t frameIndex) noexcept;

private:
    std::filesystem::path sourcePath_;
    std::string displayName_;
    core::TimelineState timeline_;
    std::shared_ptr<FrameDecoder> decoder_;
};

}  // namespace avi_player::video