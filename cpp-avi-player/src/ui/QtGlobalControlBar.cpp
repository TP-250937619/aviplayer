#include "ui/QtGlobalControlBar.h"

#include <utility>

#if AVI_PLAYER_USE_QT
#include <QString>
#endif

namespace avi_player::ui {

void QtGlobalControlBar::setTotalSessions(std::size_t totalSessions) noexcept {
    totalSessions_ = totalSessions;
}

void QtGlobalControlBar::setGlobalFrame(std::int64_t globalFrame) noexcept {
    globalFrame_ = globalFrame;
}

void QtGlobalControlBar::setMaxFrameCount(std::int64_t maxFrameCount) noexcept {
    maxFrameCount_ = maxFrameCount;
}

void QtGlobalControlBar::setCommandSink(CommandSink sink) {
    commandSink_ = std::move(sink);
}

void QtGlobalControlBar::requestPlayPause() {
    emitCommand({.type = UiCommandType::PlayPause, .frameIndex = globalFrame_});
}

void QtGlobalControlBar::requestStepForward() {
    emitCommand({.type = UiCommandType::StepForward, .frameIndex = globalFrame_ + 1});
}

void QtGlobalControlBar::requestStepBackward() {
    emitCommand({.type = UiCommandType::StepBackward, .frameIndex = globalFrame_ > 0 ? globalFrame_ - 1 : 0});
}

void QtGlobalControlBar::requestSeekFrame(std::int64_t frameIndex) {
    emitCommand({.type = UiCommandType::SeekFrame, .frameIndex = frameIndex});
}

void QtGlobalControlBar::emitCommand(UiCommand command) {
    if (commandSink_) {
        commandSink_(command);
    }
}

#if AVI_PLAYER_USE_QT
QWidget* QtGlobalControlBar::widgetHandle() const noexcept {
    return widget_;
}

QAction* QtGlobalControlBar::playPauseAction() const noexcept {
    return playPauseAction_;
}

QAction* QtGlobalControlBar::stepForwardAction() const noexcept {
    return stepForwardAction_;
}

QAction* QtGlobalControlBar::stepBackwardAction() const noexcept {
    return stepBackwardAction_;
}

QSlider* QtGlobalControlBar::timelineSlider() const noexcept {
    return timelineSlider_;
}
#endif

std::string QtGlobalControlBar::summary() const {
#if AVI_PLAYER_USE_QT
    const auto summary = QString("global-control sessions=%1 frame=%2/%3")
                             .arg(static_cast<qulonglong>(totalSessions_))
                             .arg(globalFrame_)
                             .arg(maxFrameCount_);
    return summary.toStdString();
#else
    return "global-control sessions=" + std::to_string(totalSessions_) + " frame=" + std::to_string(globalFrame_) +
           "/" + std::to_string(maxFrameCount_);
#endif
}

}  // namespace avi_player::ui
