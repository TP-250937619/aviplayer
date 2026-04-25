#include "video/VideoSession.h"

#include <algorithm>

#include "video/FrameDecoder.h"

namespace avi_player::video {

VideoSession::VideoSession(std::filesystem::path sourcePath)
    : sourcePath_(std::move(sourcePath)), displayName_(sourcePath_.filename().string()) {}

const std::filesystem::path& VideoSession::sourcePath() const noexcept {
    return sourcePath_;
}

const std::string& VideoSession::displayName() const noexcept {
    return displayName_;
}

void VideoSession::setTimeline(core::TimelineState timeline) noexcept {
    timeline_ = timeline;
}

const core::TimelineState& VideoSession::timeline() const noexcept {
    return timeline_;
}

void VideoSession::attachDecoder(std::shared_ptr<FrameDecoder> decoder) noexcept {
    decoder_ = std::move(decoder);
}

const std::shared_ptr<FrameDecoder>& VideoSession::decoder() const noexcept {
    return decoder_;
}

std::string VideoSession::backendName() const {
    return decoder_ ? decoder_->backendName() : "none";
}

void VideoSession::seekToFrame(std::int64_t frameIndex) noexcept {
    if (timeline_.totalFrames <= 0) {
        timeline_.currentFrame = 0;
        return;
    }

    timeline_.currentFrame = std::clamp<std::int64_t>(frameIndex, 0, timeline_.totalFrames - 1);
}

}  // namespace avi_player::video