#pragma once

#include <cstdint>
#include <string>

#if AVI_PLAYER_USE_QT
class QWidget;
#endif

namespace avi_player::video {

class VideoSession;

}

namespace avi_player::ui {

class QtVideoWindow {
public:
    void syncFromSession(const video::VideoSession& session);
    [[nodiscard]] std::string title() const;
    [[nodiscard]] std::string frameSummary() const;

#if AVI_PLAYER_USE_QT
    [[nodiscard]] QWidget* widgetHandle() const noexcept;
#endif

private:
    std::string title_;
    std::int64_t currentFrame_ = 0;
    std::int64_t totalFrames_ = 0;
    std::string backendName_;

#if AVI_PLAYER_USE_QT
    QWidget* widget_ = nullptr;
#endif
};

}  // namespace avi_player::ui
