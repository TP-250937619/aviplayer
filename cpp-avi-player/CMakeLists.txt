cmake_minimum_required(VERSION 3.20)
project(cpp_avi_player LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(AVI_PLAYER_USE_QT "Enable future Qt UI integration" OFF)
option(AVI_PLAYER_USE_FFMPEG "Enable future FFmpeg backend integration" OFF)
option(AVI_PLAYER_USE_OPENCV "Enable complete OpenCV AVI player" OFF)

set(AVI_PLAYER_OPENCV_NATIVE_ROOT "" CACHE PATH "Path to a local prebuilt OpenCV native package root")
set(AVI_PLAYER_OPENCV_GNU_LIB_ROOT "" CACHE PATH "Path to GNU import libraries generated from OpenCV DLLs")

add_executable(cpp_avi_player
    src/main.cpp
    src/app/ApplicationSkeleton.cpp
    src/core/MultiVideoCoordinator.cpp
    src/ui/QtGlobalControlBar.cpp
    src/ui/QtMainWindowSurface.cpp
    src/ui/QtVideoWindow.cpp
    src/ui/StubControlSurface.cpp
    src/video/FfmpegFrameDecoder.cpp
    src/video/VideoSession.cpp
)

target_include_directories(cpp_avi_player PRIVATE src)

target_compile_definitions(cpp_avi_player PRIVATE
    $<$<BOOL:${AVI_PLAYER_USE_QT}>:AVI_PLAYER_USE_QT=1>
    $<$<BOOL:${AVI_PLAYER_USE_FFMPEG}>:AVI_PLAYER_USE_FFMPEG=1>
    $<$<BOOL:${AVI_PLAYER_USE_OPENCV}>:AVI_PLAYER_USE_OPENCV=1>
)

if(AVI_PLAYER_USE_OPENCV)
    target_sources(cpp_avi_player PRIVATE src/full/OpenCvAviPlayer.cpp)

    if(AVI_PLAYER_OPENCV_NATIVE_ROOT)
        set(OPENCV_INCLUDE_DIR "${AVI_PLAYER_OPENCV_NATIVE_ROOT}/build/native/include")
        set(OPENCV_LIB_DIR "${AVI_PLAYER_OPENCV_NATIVE_ROOT}/build/native/lib/x64/v140/Release")

        if(NOT EXISTS "${OPENCV_INCLUDE_DIR}/opencv2/opencv.hpp")
            message(FATAL_ERROR "OpenCV headers not found under ${OPENCV_INCLUDE_DIR}")
        endif()
        if(NOT AVI_PLAYER_OPENCV_GNU_LIB_ROOT AND NOT EXISTS "${OPENCV_LIB_DIR}/opencv_core310.lib")
            message(FATAL_ERROR "OpenCV libraries not found under ${OPENCV_LIB_DIR}")
        endif()

        target_include_directories(cpp_avi_player PRIVATE "${OPENCV_INCLUDE_DIR}")
        if(AVI_PLAYER_OPENCV_GNU_LIB_ROOT)
            target_link_libraries(cpp_avi_player PRIVATE
                "${AVI_PLAYER_OPENCV_GNU_LIB_ROOT}/opencv_core310.dll.a"
                "${AVI_PLAYER_OPENCV_GNU_LIB_ROOT}/opencv_imgproc310.dll.a"
                "${AVI_PLAYER_OPENCV_GNU_LIB_ROOT}/opencv_highgui310.dll.a"
                "${AVI_PLAYER_OPENCV_GNU_LIB_ROOT}/opencv_videoio310.dll.a"
            )
        else()
            target_link_libraries(cpp_avi_player PRIVATE
                "${OPENCV_LIB_DIR}/opencv_core310.lib"
                "${OPENCV_LIB_DIR}/opencv_imgproc310.lib"
                "${OPENCV_LIB_DIR}/opencv_highgui310.lib"
                "${OPENCV_LIB_DIR}/opencv_videoio310.lib"
            )
        endif()
    else()
        find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs highgui videoio video)
        target_link_libraries(cpp_avi_player PRIVATE ${OpenCV_LIBS})
    endif()
endif()