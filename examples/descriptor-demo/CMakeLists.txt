cmake_minimum_required(VERSION 3.16)
project(descriptor_demo LANGUAGES CXX)

set(HEIMDALL_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../..")
list(APPEND CMAKE_MODULE_PATH "${HEIMDALL_ROOT}/cmake")
include(Heimdall)

heimdall_generate(
    YAML        ${CMAKE_CURRENT_SOURCE_DIR}/protocol/protocol.yaml
    OUTPUT_DIR  ${CMAKE_CURRENT_BINARY_DIR}/generated/protocol
    LANG        cpp
    HANDLERS    none
    MIN_VERSION 0.2.0
    CXX_STANDARD 17
)

add_executable(descriptor_demo
    src/main.cpp
    src/protocol_handlers.cpp
)
target_link_libraries(descriptor_demo PRIVATE heimdall_protocol)
