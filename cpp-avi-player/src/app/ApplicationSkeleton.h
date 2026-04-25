#pragma once

#include <filesystem>
#include <memory>
#include <string>
#include <vector>

#include "app/ApplicationConfig.h"
#include "core/MultiVideoCoordinator.h"

namespace avi_player::ui {

class ControlSurface;
struct UiCommand;

}

namespace avi_player::app {

class ApplicationSkeleton {
public:
    explicit ApplicationSkeleton(ApplicationConfig config = {});

    void bootstrapDemoSessions();
    void bootstrapSessions(const std::vector<std::filesystem::path>& sourcePaths);
    [[nodiscard]] std::string describe() const;

private:
    void handleUiCommand(const ui::UiCommand& command);

    ApplicationConfig config_;
    core::MultiVideoCoordinator coordinator_;
    std::shared_ptr<ui::ControlSurface> controlSurface_;
};

}  // namespace avi_player::app