#include "ui/StubControlSurface.h"

#include <utility>

namespace avi_player::ui {

void StubControlSurface::setCommandHandler(CommandHandler handler) {
    commandHandler_ = std::move(handler);
    if (commandHandler_) {
        commandHandler_({.type = UiCommandType::PlayPause, .frameIndex = 0});
        lastCommandType_ = UiCommandType::PlayPause;
    }
}

void StubControlSurface::syncFromCoordinator(const core::MultiVideoCoordinator& coordinator) {
    syncedSessionCount_ = coordinator.sessionCount();
}

std::string StubControlSurface::name() const {
    return "stub-control-surface";
}

std::string StubControlSurface::describe() const {
    std::string lastCommand = "play-pause";
    if (lastCommandType_ == UiCommandType::StepForward) {
        lastCommand = "step-forward";
    } else if (lastCommandType_ == UiCommandType::StepBackward) {
        lastCommand = "step-backward";
    } else if (lastCommandType_ == UiCommandType::SeekFrame) {
        lastCommand = "seek-frame";
    }

    return "Stub UI active. Planned replacement: Qt multi-window surface with global timeline slider. Synced sessions=" +
           std::to_string(syncedSessionCount_) + ", last-command=" + lastCommand + ".";
}

}  // namespace avi_player::ui