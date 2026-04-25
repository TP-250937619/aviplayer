#include "full/OpenCvAviPlayer.h"

#include <algorithm>
#include <chrono>
#include <iostream>
#include <limits>
#include <sstream>

#include <opencv2/core/core_c.h>
#include <opencv2/highgui/highgui_c.h>
#include <opencv2/imgproc/imgproc_c.h>
#include <opencv2/videoio/videoio_c.h>

namespace avi_player::full {

namespace {

struct VideoState {
    std::filesystem::path sourcePath;
    std::string title;
    CvCapture* capture = nullptr;
    IplImage* displayFrame = nullptr;
    std::int64_t totalFrames = 0;
    std::int64_t currentFrame = 0;
    double fps = 30.0;
    int trackbarValue = 0;
    int pendingSeek = -1;
};

std::string makeVideoWindowName(std::size_t index, const std::filesystem::path& path) {
    std::ostringstream stream;
    stream << "AVI " << index + 1 << " - " << path.filename().string();
    return stream.str();
}

bool seekAndRead(VideoState& state, std::int64_t targetFrame) {
    if (state.totalFrames <= 0) {
        return false;
    }

    const auto clamped = std::clamp<std::int64_t>(targetFrame, 0, state.totalFrames - 1);
    if (!cvSetCaptureProperty(state.capture, CV_CAP_PROP_POS_FRAMES, static_cast<double>(clamped))) {
        return false;
    }

    IplImage* frame = cvQueryFrame(state.capture);
    if (!frame) {
        return false;
    }

    if (state.displayFrame) {
        cvReleaseImage(&state.displayFrame);
    }
    state.displayFrame = cvCloneImage(frame);
    if (!state.displayFrame) {
        return false;
    }

    state.currentFrame = clamped;
    state.trackbarValue = static_cast<int>(clamped);
    state.pendingSeek = -1;
    return true;
}

void annotateFrame(VideoState& state) {
    if (!state.displayFrame) {
        return;
    }

    const auto label =
        state.sourcePath.filename().string() + " | frame " + std::to_string(state.currentFrame) + "/" +
        std::to_string(std::max<std::int64_t>(0, state.totalFrames - 1));

    CvFont font;
    cvInitFont(&font, CV_FONT_HERSHEY_SIMPLEX, 0.7, 0.7, 0.0, 2, 8);
    cvPutText(state.displayFrame, label.c_str(), cvPoint(12, 28), &font, cvScalar(30, 255, 30, 0));
}

void updateControlPanel(IplImage* panel,
                        bool isPlaying,
                        std::int64_t globalFrame,
                        std::int64_t maxFrames,
                        std::size_t videoCount) {
    CvFont titleFont;
    CvFont bodyFont;
    cvInitFont(&titleFont, CV_FONT_HERSHEY_SIMPLEX, 0.9, 0.9, 0.0, 2, 8);
    cvInitFont(&bodyFont, CV_FONT_HERSHEY_SIMPLEX, 0.64, 0.64, 0.0, 1, 8);

    cvSet(panel, cvScalar(24, 24, 24, 0), nullptr);
    cvPutText(panel,
              "AVI Player (OpenCV Complete Mode)",
              cvPoint(20, 38),
              &titleFont,
              cvScalar(0, 220, 255, 0));

    const auto summary =
        "Videos: " + std::to_string(videoCount) + "  Global frame: " + std::to_string(globalFrame) + "/" +
        std::to_string(std::max<std::int64_t>(0, maxFrames - 1));
    cvPutText(panel, summary.c_str(), cvPoint(20, 74), &bodyFont, cvScalar(220, 220, 220, 0));

    const auto status = std::string("Status: ") + (isPlaying ? "Playing" : "Paused");
    cvPutText(panel,
              status.c_str(),
              cvPoint(20, 108),
              &bodyFont,
              isPlaying ? cvScalar(0, 255, 0, 0) : cvScalar(255, 220, 0, 0));

    cvPutText(panel,
              "Controls: SPACE Play/Pause | A/Left Step Back | D/Right Step Forward | R Reset | Q/Esc Quit",
              cvPoint(20, 145),
              &bodyFont,
              cvScalar(200, 200, 200, 0));
}

int decodeKeyCode(int key) {
    if (key == 2424832 || key == 81) {
        return 'A';
    }
    if (key == 2555904 || key == 83) {
        return 'D';
    }
    return key;
}

}  // namespace

int OpenCvAviPlayer::run(const std::vector<std::filesystem::path>& sourcePaths) {
    if (sourcePaths.empty()) {
        std::cerr << "No input AVI files provided.\n";
        std::cerr << "Usage: cpp_avi_player <file1.avi> <file2.avi> ...\n";
        return 2;
    }

    std::vector<VideoState> videos;
    videos.reserve(sourcePaths.size());

    std::int64_t maxFrameCount = 0;
    double minFps = std::numeric_limits<double>::max();

    for (std::size_t idx = 0; idx < sourcePaths.size(); ++idx) {
        VideoState state;
        state.sourcePath = sourcePaths[idx];
        state.title = makeVideoWindowName(idx, state.sourcePath);

        state.capture = cvCreateFileCapture(state.sourcePath.string().c_str());
        if (!state.capture) {
            std::cerr << "Failed to open: " << state.sourcePath << "\n";
            continue;
        }

        state.totalFrames = static_cast<std::int64_t>(cvGetCaptureProperty(state.capture, CV_CAP_PROP_FRAME_COUNT));
        if (state.totalFrames <= 0) {
            state.totalFrames = 1;
        }

        state.fps = cvGetCaptureProperty(state.capture, CV_CAP_PROP_FPS);
        if (state.fps <= 0.0) {
            state.fps = 30.0;
        }

        if (!seekAndRead(state, 0)) {
            std::cerr << "Failed to decode first frame: " << state.sourcePath << "\n";
            continue;
        }

        maxFrameCount = std::max(maxFrameCount, state.totalFrames);
        minFps = std::min(minFps, state.fps);
        videos.push_back(std::move(state));
    }

    if (videos.empty()) {
        std::cerr << "No AVI files could be opened.\n";
        return 3;
    }

    for (std::size_t idx = 0; idx < videos.size(); ++idx) {
        auto& video = videos[idx];
        cvNamedWindow(video.title.c_str(), CV_WINDOW_NORMAL);
        cvCreateTrackbar("Frame",
                         video.title.c_str(),
                         &video.trackbarValue,
                         static_cast<int>(std::max<std::int64_t>(1, video.totalFrames - 1)),
                         nullptr);
    }

    cvNamedWindow("Global Control", CV_WINDOW_AUTOSIZE);
    int globalTrackbarValue = 0;
    int pendingGlobalSeek = -1;
    cvCreateTrackbar("All Frames",
                     "Global Control",
                     &globalTrackbarValue,
                     static_cast<int>(std::max<std::int64_t>(1, maxFrameCount - 1)),
                     nullptr);

    bool playing = false;
    IplImage* controlPanel = cvCreateImage(cvSize(980, 190), IPL_DEPTH_8U, 3);
    if (!controlPanel) {
        std::cerr << "Failed to create control panel image.\n";
        return 4;
    }

    const double effectiveFps = std::clamp(minFps, 5.0, 120.0);
    const auto frameInterval = std::chrono::milliseconds(static_cast<int>(1000.0 / effectiveFps));
    auto nextFrameTick = std::chrono::steady_clock::now();

    auto syncGlobalTrackbar = [&]() {
        std::int64_t maxCurrent = 0;
        for (const auto& video : videos) {
            maxCurrent = std::max(maxCurrent, video.currentFrame);
        }
        globalTrackbarValue = static_cast<int>(maxCurrent);
        cvSetTrackbarPos("All Frames", "Global Control", globalTrackbarValue);
    };

    auto stepAllTo = [&](std::int64_t frameIndex) {
        for (auto& video : videos) {
            const auto target = std::min<std::int64_t>(frameIndex, video.totalFrames - 1);
            seekAndRead(video, target);
            cvSetTrackbarPos("Frame", video.title.c_str(), video.trackbarValue);
        }
        syncGlobalTrackbar();
    };

    auto stepAllBy = [&](std::int64_t delta) {
        bool moved = false;
        for (auto& video : videos) {
            const auto target = video.currentFrame + delta;
            moved = seekAndRead(video, target) || moved;
            cvSetTrackbarPos("Frame", video.title.c_str(), video.trackbarValue);
        }
        if (!moved) {
            playing = false;
        }
        syncGlobalTrackbar();
    };

    while (true) {
        const int requestedGlobal = cvGetTrackbarPos("All Frames", "Global Control");
        if (requestedGlobal != globalTrackbarValue) {
            pendingGlobalSeek = requestedGlobal;
        }

        for (auto& video : videos) {
            const int requested = cvGetTrackbarPos("Frame", video.title.c_str());
            if (requested != video.trackbarValue) {
                video.pendingSeek = requested;
            }
        }

        if (pendingGlobalSeek >= 0) {
            stepAllTo(pendingGlobalSeek);
            pendingGlobalSeek = -1;
        }

        for (auto& video : videos) {
            if (video.pendingSeek >= 0) {
                seekAndRead(video, video.pendingSeek);
                cvSetTrackbarPos("Frame", video.title.c_str(), video.trackbarValue);
                syncGlobalTrackbar();
            }
        }

        if (playing) {
            const auto now = std::chrono::steady_clock::now();
            if (now >= nextFrameTick) {
                stepAllBy(1);
                nextFrameTick = now + frameInterval;
            }
        }

        std::int64_t globalFrame = 0;
        for (auto& video : videos) {
            annotateFrame(video);
            cvShowImage(video.title.c_str(), video.displayFrame);
            globalFrame = std::max(globalFrame, video.currentFrame);
        }

        updateControlPanel(controlPanel, playing, globalFrame, maxFrameCount, videos.size());
        cvShowImage("Global Control", controlPanel);

        int key = cvWaitKey(1);
        if (key < 0) {
            continue;
        }

        key = decodeKeyCode(key);
        if (key == 27 || key == 'q' || key == 'Q') {
            break;
        }
        if (key == ' ') {
            playing = !playing;
            if (playing) {
                nextFrameTick = std::chrono::steady_clock::now();
            }
            continue;
        }
        if (key == 'a' || key == 'A') {
            playing = false;
            stepAllBy(-1);
            continue;
        }
        if (key == 'd' || key == 'D') {
            playing = false;
            stepAllBy(1);
            continue;
        }
        if (key == 'r' || key == 'R') {
            playing = false;
            stepAllTo(0);
            continue;
        }
    }

    if (controlPanel) {
        cvReleaseImage(&controlPanel);
    }
    for (auto& video : videos) {
        if (video.displayFrame) {
            cvReleaseImage(&video.displayFrame);
        }
        if (video.capture) {
            cvReleaseCapture(&video.capture);
        }
    }
    cvDestroyAllWindows();
    return 0;
}

}  // namespace avi_player::full
