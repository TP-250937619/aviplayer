#pragma once

#include <memory>
#include <vector>

#include "ui/ControlSurface.h"
#include "ui/QtGlobalControlBar.h"
#include "ui/QtVideoWindow.h"

#if AVI_PLAYER_USE_QT
class QMainWindow;
class QWidget;
#endif

namespace avi_player::ui {

class QtMainWindowSurface final : public ControlSurface {
public:
    void setCommandHandler(CommandHandler handler) override;
    void syncFromCoordinator(const core::MultiVideoCoordinator& coordinator) override;
    [[nodiscard]] std::string name() const override;
    [[nodiscard]] std::string describe() const override;

#if AVI_PLAYER_USE_QT
    [[nodiscard]] QMainWindow* mainWindowHandle() const noexcept;
    [[nodiscard]] QWidget* centralWidgetHandle() const noexcept;
#endif

private:
    void buildControlTree(std::size_t sessionCount);

    QtGlobalControlBar globalControlBar_;
    std::vector<QtVideoWindow> videoWindows_;
    CommandHandler commandHandler_;
    std::size_t controlTreeVideoCount_ = 0;
    UiCommandType lastCommandType_ = UiCommandType::PlayPause;

#if AVI_PLAYER_USE_QT
    QMainWindow* mainWindow_ = nullptr;
    QWidget* centralWidget_ = nullptr;
#endif
};

}  // namespace avi_player::ui
