#include "ui/QtMainWindowSurface.h"

#include <sstream>
#include <utility>

#include "core/MultiVideoCoordinator.h"

namespace avi_player::ui {

void QtMainWindowSurface::setCommandHandler(CommandHandler handler) {
    commandHandler_ = std::move(handler);
    globalControlBar_.setCommandSink([this](const UiCommand& command) {
        lastCommandType_ = command.type;
        if (commandHandler_) {
            commandHandler_(command);
        }
    });
}

void QtMainWindowSurface::buildControlTree(std::size_t sessionCount) {
    controlTreeVideoCount_ = sessionCount;
}

void QtMainWindowSurface::syncFromCoordinator(const core::MultiVideoCoordinator& coordinator) {
    buildControlTree(coordinator.sessionCount());

    globalControlBar_.setTotalSessions(coordinator.sessionCount());
    globalControlBar_.setGlobalFrame(coordinator.globalFrame());
    globalControlBar_.setMaxFrameCount(coordinator.maxFrameCount());

    videoWindows_.clear();
    videoWindows_.reserve(coordinator.sessionCount());
    for (const auto& session : coordinator.sessions()) {
        QtVideoWindow window;
        window.syncFromSession(*session);
        videoWindows_.push_back(window);
    }
}

std::string QtMainWindowSurface::name() const {
#if AVI_PLAYER_USE_QT
    return "qt-main-window-typed";
#else
    return "qt-main-window-stub";
#endif
}

std::string QtMainWindowSurface::describe() const {
    std::ostringstream stream;
#if AVI_PLAYER_USE_QT
    stream << "Qt typed surface active. ";
#else
    stream << "Qt surface skeleton active. ";
#endif
    stream << globalControlBar_.summary();
    stream << " windows=" << videoWindows_.size();
    stream << " tree-videos=" << controlTreeVideoCount_;

    std::string lastCommand = "play-pause";
    if (lastCommandType_ == UiCommandType::StepForward) {
        lastCommand = "step-forward";
    } else if (lastCommandType_ == UiCommandType::StepBackward) {
        lastCommand = "step-backward";
    } else if (lastCommandType_ == UiCommandType::SeekFrame) {
        lastCommand = "seek-frame";
    }
    stream << " last-command=" << lastCommand;

    for (const auto& window : videoWindows_) {
        stream << " | " << window.title() << "(" << window.frameSummary() << ")";
    }
    return stream.str();
}

#if AVI_PLAYER_USE_QT
QMainWindow* QtMainWindowSurface::mainWindowHandle() const noexcept {
    return mainWindow_;
}

QWidget* QtMainWindowSurface::centralWidgetHandle() const noexcept {
    return centralWidget_;
}
#endif

}  // namespace avi_player::ui
