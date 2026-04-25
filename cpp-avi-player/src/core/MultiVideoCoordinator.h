#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

#include "video/VideoSession.h"

namespace avi_player::core {

class MultiVideoCoordinator {
public:
    using SessionHandle = std::shared_ptr<video::VideoSession>;

    void addSession(SessionHandle session);
    void clear();

    [[nodiscard]] std::size_t sessionCount() const noexcept;
    [[nodiscard]] const std::vector<SessionHandle>& sessions() const noexcept;

    void seekAll(std::int64_t frameIndex) noexcept;
    void stepAllForward() noexcept;
    void stepAllBackward() noexcept;

    [[nodiscard]] std::int64_t globalFrame() const noexcept;
    [[nodiscard]] std::int64_t maxFrameCount() const noexcept;

private:
    std::vector<SessionHandle> sessions_;
};

}  // namespace avi_player::core