cmake_minimum_required(VERSION 3.16...3.21)
project(io_client VERSION 5.0.0)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
option(IO_CLIENT_EVDEV "Use explicit evdev devices for native Wayland/X11 capture" ${CMAKE_HOST_LINUX})
set(IO_CLIENT_SDL_LIBRARY "" CACHE FILEPATH "Existing SDL3 runtime; use bundled SDL3 headers (offline build)")
set(IO_CLIENT_GUI_PROFILE "dev" CACHE STRING "Cargo build profile for the desktop client (dev or release)")
set_property(CACHE IO_CLIENT_GUI_PROFILE PROPERTY STRINGS dev release)
set(IO_CLIENT_CARGO_TARGET_DIR "${CMAKE_CURRENT_BINARY_DIR}/gui-target" CACHE PATH "Cargo target cache")
if(IO_CLIENT_GUI_PROFILE STREQUAL "dev")
    set(IO_CLIENT_GUI_OUTPUT debug)
elseif(IO_CLIENT_GUI_PROFILE STREQUAL "release")
    set(IO_CLIENT_GUI_OUTPUT release)
else()
    message(FATAL_ERROR "IO_CLIENT_GUI_PROFILE must be dev or release")
endif()

string(TIMESTAMP TODAY "%Y.%m.%d %H:%M")
add_compile_definitions(TIMESTAMP="${TODAY}")

if ("${CMAKE_SYSTEM_NAME}" MATCHES "Linux")
    add_definitions(-DUNIX=1)
    add_definitions(-DLINUX=1)
    set(client_PLATFORM_DEPS
            pthread)
endif()

if (WIN32 OR WIN64)
    if(CMAKE_SIZEOF_VOID_P EQUAL 8)
        set(SDL3_LIBRARIES "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/bin/x64/SDL3.lib")
        set(SDL3_DLLS "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/bin/x64/SDL3.dll")
        set(client_PLATFORM_DEPS
	        ws2_32
            iphlpapi)
    elseif(CMAKE_SIZEOF_VOID_P EQUAL 4)
        set(SDL3_LIBRARIES "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/bin/x86/SDL3.lib")
        set(SDL3_DLLS "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/bin/x86/SDL3.dll")
        set(client_PLATFORM_DEPS
            wsock32
            iphlpapi)
    endif()


    set(SDL3_INCLUDE_DIRS "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/include")

else ()
    # On macOS, always build from source to support universal binaries (arm64+x86_64).
    # Homebrew SDL3 is typically single-architecture only.
    if(IO_CLIENT_SDL_LIBRARY)
        add_library(SDL3::SDL3 SHARED IMPORTED)
        set_target_properties(SDL3::SDL3 PROPERTIES
            IMPORTED_LOCATION "${IO_CLIENT_SDL_LIBRARY}"
            INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_SOURCE_DIR}/../deps/sdl3/include")
        set(SDL3_FOUND TRUE)
    elseif(NOT APPLE)
        find_package(SDL3 QUIET)
    endif()
    if(NOT SDL3_FOUND)
        include(FetchContent)
        FetchContent_Declare(
            SDL3
            GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
            GIT_TAG release-3.2.22
            GIT_SHALLOW TRUE
        )
        set(SDL_SHARED ON CACHE BOOL "" FORCE)
        set(SDL_STATIC OFF CACHE BOOL "" FORCE)
        set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
        FetchContent_MakeAvailable(SDL3)
    endif()
    set(SDL3_LIBRARIES SDL3::SDL3)
    set(SDL3_INCLUDE_DIRS "")
endif ()

set(io_client_SOURCES
    ../deps/mongoose/mongoose.c
    ../deps/mongoose/mongoose.h

    src/argparse.c
    src/argparse.h
    src/io_client.cpp
    src/client_util.cpp
    src/client_util.hpp
    src/network_helper.cpp
    src/network_helper.hpp
    src/gamepad_helper.cpp
    src/gamepad_helper.hpp
    src/uiohook_helper.hpp)

add_executable(${PROJECT_NAME} ${io_client_SOURCES})

if(IO_CLIENT_EVDEV)
    if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
        message(FATAL_ERROR "evdev is Linux-only")
    endif()
    target_sources(${PROJECT_NAME} PRIVATE src/uiohook_helper_evdev.cpp src/evdev_translate.cpp src/evdev_devices.cpp)
    target_compile_definitions(${PROJECT_NAME} PRIVATE IO_CLIENT_EVDEV=1)
else()
    target_sources(${PROJECT_NAME} PRIVATE src/uiohook_helper.cpp)
    add_subdirectory(../deps/libuiohook ${CMAKE_CURRENT_BINARY_DIR}/libuiohook)
    target_link_libraries(${PROJECT_NAME} uiohook)
endif()

target_link_libraries(${PROJECT_NAME}
    ${SDL3_LIBRARIES}
    ${client_PLATFORM_DEPS})

target_include_directories(${PROJECT_NAME} PRIVATE
    ${SDL3_INCLUDE_DIRS}
    ../deps/libuiohook/include
    ../deps/common
    ../deps/mongoose
)

if (WIN32 OR WIN64)
    if (MSVC)
        add_definitions(/MP /d2FH4-)
    endif()

    # Copy dependencies
    add_custom_command(TARGET ${PROJECT_NAME} POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
        ${SDL3_DLLS}
        $<TARGET_FILE_DIR:${PROJECT_NAME}>)
    install(FILES ${SDL3_DLLS} DESTINATION ${PROJECT_NAME})

endif()

install(TARGETS ${PROJECT_NAME} DESTINATION ${PROJECT_NAME})

include(CTest)
if(BUILD_TESTING AND IO_CLIENT_EVDEV)
    add_executable(sender_tests tests/sender_tests.cpp src/evdev_translate.cpp src/evdev_devices.cpp src/network_helper.cpp src/client_util.cpp src/argparse.c ../deps/mongoose/mongoose.c)
    target_include_directories(sender_tests PRIVATE src ../deps/libuiohook/include ../deps/common ../deps/mongoose)
    target_compile_definitions(sender_tests PRIVATE IO_CLIENT_EVDEV=1)
    target_link_libraries(sender_tests PRIVATE ${SDL3_LIBRARIES} pthread)
    add_test(NAME sender_synthetic COMMAND sender_tests)
endif()

# Optional native GPUI desktop shell; no installation, capture or autostart during build.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    find_program(IO_CLIENT_CARGO cargo HINTS "$ENV{HOME}/.cargo/bin")
    if(IO_CLIENT_CARGO)
        add_custom_target(sender_gui
            COMMAND ${CMAKE_COMMAND} -E env RUSTC_WRAPPER=
                ${IO_CLIENT_CARGO} build --locked --offline --profile ${IO_CLIENT_GUI_PROFILE}
                --manifest-path ${CMAKE_CURRENT_SOURCE_DIR}/gui/Cargo.toml
                --target-dir ${IO_CLIENT_CARGO_TARGET_DIR}
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                ${IO_CLIENT_CARGO_TARGET_DIR}/${IO_CLIENT_GUI_OUTPUT}/input-overlay-sender
                ${CMAKE_CURRENT_BINARY_DIR}/input-overlay-sender
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                ${CMAKE_CURRENT_SOURCE_DIR}/gui/test_helper.py
                ${CMAKE_CURRENT_BINARY_DIR}/input-overlay-test-helper.py
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                ${CMAKE_CURRENT_SOURCE_DIR}/gui/access_setup.py
                ${CMAKE_CURRENT_BINARY_DIR}/input-overlay-access-setup.py
            DEPENDS io_client
            USES_TERMINAL)
        configure_file(gui/input-overlay-sender.desktop.in
            ${CMAKE_CURRENT_BINARY_DIR}/input-overlay-sender.desktop @ONLY)
        # Explicit user-only registration gives native Wayland windows their icon.
        add_custom_target(sender_desktop
            COMMAND /usr/bin/python3 ${CMAKE_CURRENT_SOURCE_DIR}/gui/desktop.py
                --binary ${CMAKE_CURRENT_BINARY_DIR}/input-overlay-sender
                --icon ${CMAKE_CURRENT_SOURCE_DIR}/gui/input-overlay-sender.svg
            DEPENDS sender_gui
            VERBATIM)
    endif()
endif()

if(BUILD_TESTING AND IO_CLIENT_EVDEV)
    find_package(Python3 COMPONENTS Interpreter QUIET)
    if(Python3_Interpreter_FOUND)
        add_executable(sender_lifecycle_stub src/io_client.cpp src/client_util.cpp
            src/network_helper.cpp src/argparse.c src/evdev_devices.cpp src/evdev_translate.cpp
            tests/capture_stub.cpp ../deps/mongoose/mongoose.c)
        target_compile_definitions(sender_lifecycle_stub PRIVATE IO_CLIENT_EVDEV=1)
        target_include_directories(sender_lifecycle_stub PRIVATE src ../deps/libuiohook/include ../deps/common ../deps/mongoose)
        target_link_libraries(sender_lifecycle_stub PRIVATE ${SDL3_LIBRARIES} pthread)
        add_test(NAME sender_lifecycle COMMAND ${Python3_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/lifecycle_test.py $<TARGET_FILE:sender_lifecycle_stub>)
        add_test(NAME temporary_access_synthetic COMMAND ${Python3_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_temporary_access.py)
        add_test(NAME everyday_access_synthetic COMMAND ${Python3_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_access_setup.py)
        set_tests_properties(sender_synthetic sender_lifecycle PROPERTIES TIMEOUT 15)
    endif()
endif()
