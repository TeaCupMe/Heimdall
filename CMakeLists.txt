cmake_minimum_required(VERSION 3.16)
project(heimdall NONE)

option(HEIMDALL_BUILD_EXAMPLES "Build Heimdall examples" OFF)
if(HEIMDALL_BUILD_EXAMPLES)
    add_subdirectory(examples/minimal-firmware)
endif()
