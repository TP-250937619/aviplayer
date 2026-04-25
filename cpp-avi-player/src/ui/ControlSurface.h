#pragma once

#include <functional>
#include <string>

#include "ui/UiCommand.h"

namespace avi_player::core {

class MultiVideoCoordinator;

}

namespace avi_player::ui {

class ControlSurface {
public:
    using CommandHandler = std::function<void(const UiCommand&)>;

    virtual ~ControlSurface() = default;

    virtual void setCommandHandler(CommandHandler handler) = 0;
    virtual void syncFromCoordinator(const core::MultiVideoCoordinator& coordinator) = 0;
    [[nodiscard]] virtual std::string name() const = 0;
    [[nodiscard]] virtual std::string describe() const = 0;
};

}  // namespace avi_player::ui