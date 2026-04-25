#include "video/FfmpegFrameDecoder.h"

#include <cstdint>

namespace avi_player::video {

bool FfmpegFrameDecoder::open(const std::filesystem::path& sourcePath) {
    sourcePath_ = sourcePath;

    // Stub metadata until FFmpeg is linked in. The interface shape matches the planned backend.
    const auto nameHash = static_cast<std::int64_t>(std::filesystem::hash_value(sourcePath_));
    const auto offset = 900 + (nameHash % 401);
    timeline_ = {.currentFrame = 0, .totalFrames = offset, .fps = 1000.0};
    return !sourcePath_.empty();
}

core::TimelineState FfmpegFrameDecoder::timeline() const {
    return timeline_;
}

std::string FfmpegFrameDecoder::backendName() const {
#if AVI_PLAYER_USE_FFMPEG
    return "ffmpeg";
#else
    return "ffmpeg-stub";
#endif
}

}  // namespace avi_player::video