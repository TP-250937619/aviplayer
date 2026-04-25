#pragma once

#include <cstdint>

namespace avi_player::ui {

enum class UiCommandType {
    PlayPause,
    StepForward,
    StepBackward,
    SeekFrame,
};

struct UiCommand {
    UiCommandType type = UiCommandType::PlayPause;
    std::int64_t frameIndex = 0;
};

}  // namespace avi_player::ui