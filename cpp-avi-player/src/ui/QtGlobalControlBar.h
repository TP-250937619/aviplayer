#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>

#include "ui/UiCommand.h"

#if AVI_PLAYER_USE_QT
class QAction;
class QSlider;
class QWidget;
#endif

namespace avi_player::ui {

class QtGlobalControlBar {
public:
    using CommandSink = std::function<void(const UiCommand&)>;

    void setTotalSessions(std::size_t totalSessions) noexcept;
    void setGlobalFrame(std::int64_t globalFrame) noexcept;
    void setMaxFrameCount(std::int64_t maxFrameCount) noexcept;
    void setCommandSink(CommandSink sink);

    void requestPlayPause();
    void requestStepForward();
    void requestStepBackward();
    void requestSeekFrame(std::int64_t frameIndex);

#if AVI_PLAYER_USE_QT
    [[nodiscard]] QWidget* widgetHandle() const noexcept;
    [[nodiscard]] QAction* playPauseAction() const noexcept;
    [[nodiscard]] QAction* stepForwardAction() const noexcept;
    [[nodiscard]] QAction* stepBackwardAction() const noexcept;
    [[nodiscard]] QSlider* timelineSlider() const noexcept;
#endif

    [[nodiscard]] std::string summary() const;

private:
    void emitCommand(UiCommand command);

    std::size_t totalSessions_ = 0;
    std::int64_t globalFrame_ = 0;
    std::int64_t maxFrameCount_ = 0;
    CommandSink commandSink_;

#if AVI_PLAYER_USE_QT
    QWidget* widget_ = nullptr;
    QAction* playPauseAction_ = nullptr;
    QAction* stepForwardAction_ = nullptr;
    QAction* stepBackwardAction_ = nullptr;
    QSlider* timelineSlider_ = nullptr;
#endif
};

}  // namespace avi_player::ui
