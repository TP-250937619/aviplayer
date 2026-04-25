#include <iostream>
#include <vector>

#include "app/ApplicationSkeleton.h"
#if AVI_PLAYER_USE_OPENCV
#include "full/OpenCvAviPlayer.h"
#endif

int main(int argc, char* argv[]) {
    std::vector<std::filesystem::path> sourcePaths;
    sourcePaths.reserve(argc > 1 ? static_cast<std::size_t>(argc - 1) : 0);
    for (int index = 1; index < argc; ++index) {
        sourcePaths.emplace_back(argv[index]);
    }

#if AVI_PLAYER_USE_OPENCV
    avi_player::full::OpenCvAviPlayer player;
    return player.run(sourcePaths);
#else
    avi_player::app::ApplicationSkeleton app;
    if (sourcePaths.empty()) {
        app.bootstrapDemoSessions();
    } else {
        app.bootstrapSessions(sourcePaths);
    }

    std::cout << app.describe();
    return 0;
#endif
}