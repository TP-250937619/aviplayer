#include "core/MultiVideoCoordinator.h"

#include <algorithm>

namespace avi_player::core {

void MultiVideoCoordinator::addSession(SessionHandle session) {
    if (session) {
        sessions_.push_back(std::move(session));
    }
}

void MultiVideoCoordinator::clear() {
    sessions_.clear();
}

std::size_t MultiVideoCoordinator::sessionCount() const noexcept {
    return sessions_.size();
}

const std::vector<MultiVideoCoordinator::SessionHandle>& MultiVideoCoordinator::sessions() const noexcept {
    return sessions_;
}

void MultiVideoCoordinator::seekAll(std::int64_t frameIndex) noexcept {
    for (const auto& session : sessions_) {
        session->seekToFrame(frameIndex);
    }
}

void MultiVideoCoordinator::stepAllForward() noexcept {
    for (const auto& session : sessions_) {
        session->seekToFrame(session->timeline().currentFrame + 1);
    }
}

void MultiVideoCoordinator::stepAllBackward() noexcept {
    for (const auto& session : sessions_) {
        session->seekToFrame(session->timeline().currentFrame - 1);
    }
}

std::int64_t MultiVideoCoordinator::globalFrame() const noexcept {
    if (sessions_.empty()) {
        return 0;
    }

    std::int64_t value = sessions_.front()->timeline().currentFrame;
    for (const auto& session : sessions_) {
        value = std::min(value, session->timeline().currentFrame);
    }
    return value;
}

std::int64_t MultiVideoCoordinator::maxFrameCount() const noexcept {
    std::int64_t value = 0;
    for (const auto& session : sessions_) {
        value = std::max(value, session->timeline().totalFrames);
    }
    return value;
}

}  // namespace avi_player::core