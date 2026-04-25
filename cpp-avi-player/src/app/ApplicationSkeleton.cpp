#include "app/ApplicationSkeleton.h"

#include <cstdint>
#include <sstream>

#include "ui/QtMainWindowSurface.h"
#include "ui/StubControlSurface.h"
#include "ui/UiCommand.h"
#include "video/FfmpegFrameDecoder.h"

namespace avi_player::app {

ApplicationSkeleton::ApplicationSkeleton(ApplicationConfig config)
    : config_(config) {
    if (config_.preferQtUi) {
        controlSurface_ = std::make_shared<ui::QtMainWindowSurface>();
    } else {
        controlSurface_ = std::make_shared<ui::StubControlSurface>();
    }

    controlSurface_->setCommandHandler([this](const ui::UiCommand& command) { handleUiCommand(command); });
}

void ApplicationSkeleton::handleUiCommand(const ui::UiCommand& command) {
    if (coordinator_.sessionCount() == 0) {
        return;
    }

    switch (command.type) {
        case ui::UiCommandType::PlayPause:
            coordinator_.stepAllForward();
            break;
        case ui::UiCommandType::StepForward:
            coordinator_.stepAllForward();
            break;
        case ui::UiCommandType::StepBackward:
            coordinator_.stepAllBackward();
            break;
        case ui::UiCommandType::SeekFrame:
            coordinator_.seekAll(command.frameIndex);
            break;
    }

    controlSurface_->syncFromCoordinator(coordinator_);
}

void ApplicationSkeleton::bootstrapDemoSessions() {
    bootstrapSessions({"camera_01.avi", "camera_02.avi", "camera_03.avi"});
}

void ApplicationSkeleton::bootstrapSessions(const std::vector<std::filesystem::path>& sourcePaths) {
    coordinator_.clear();

    auto makeSession = [](const std::filesystem::path& sourcePath) {
        auto decoder = std::make_shared<video::FfmpegFrameDecoder>();
        decoder->open(sourcePath);

        auto session = std::make_shared<video::VideoSession>(sourcePath);
        session->attachDecoder(decoder);
        session->setTimeline(decoder->timeline());
        return session;
    };

    for (const auto& sourcePath : sourcePaths) {
        coordinator_.addSession(makeSession(sourcePath));
    }

    if (coordinator_.sessionCount() == 0) {
        controlSurface_->syncFromCoordinator(coordinator_);
        return;
    }

    coordinator_.seekAll(10);
    coordinator_.stepAllForward();
    coordinator_.stepAllBackward();
    controlSurface_->syncFromCoordinator(coordinator_);
}

std::string ApplicationSkeleton::describe() const {
    std::ostringstream stream;
    stream << "cpp_avi_player skeleton\n";
    stream << "app: " << std::string(ApplicationConfig::appName()) << "\n";
    stream << "sessions: " << coordinator_.sessionCount() << "\n";
    stream << "global frame: " << coordinator_.globalFrame() << "\n";
    stream << "max frame count: " << coordinator_.maxFrameCount() << "\n";
    stream << "ui: " << controlSurface_->name() << "\n";
    stream << "ui-note: " << controlSurface_->describe() << "\n";
    stream << "planned UI: Qt windows + global control bar\n";
    stream << "planned backend: FFmpeg frame decoding + synchronized timeline\n";
    for (const auto& session : coordinator_.sessions()) {
        stream << "session " << session->displayName() << " backend=" << session->backendName()
               << " frame=" << session->timeline().currentFrame << "/" << session->timeline().totalFrames << "\n";
    }
    return stream.str();
}

}  // namespace avi_player::app