#include "ui/QtVideoWindow.h"

#include "video/VideoSession.h"

namespace avi_player::ui {

void QtVideoWindow::syncFromSession(const video::VideoSession& session) {
    title_ = session.displayName();
    currentFrame_ = session.timeline().currentFrame;
    totalFrames_ = session.timeline().totalFrames;
    backendName_ = session.backendName();
}

std::string QtVideoWindow::title() const {
    return title_;
}

std::string QtVideoWindow::frameSummary() const {
    return backendName_ + " frame=" + std::to_string(currentFrame_) + "/" + std::to_string(totalFrames_);
}

#if AVI_PLAYER_USE_QT
QWidget* QtVideoWindow::widgetHandle() const noexcept {
    return widget_;
}
#endif

}  // namespace avi_player::ui
