#pragma once

#include "core/MultiVideoCoordinator.h"
#include "ui/ControlSurface.h"

namespace avi_player::ui {

class StubControlSurface final : public ControlSurface {
public:
    void setCommandHandler(CommandHandler handler) override;
    void syncFromCoordinator(const core::MultiVideoCoordinator& coordinator) override;
    [[nodiscard]] std::string name() const override;
    [[nodiscard]] std::string describe() const override;

private:
    std::size_t syncedSessionCount_ = 0;
    CommandHandler commandHandler_;
    UiCommandType lastCommandType_ = UiCommandType::PlayPause;
};

}  // namespace avi_player::ui