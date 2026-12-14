# Heimdall CMake integration
#
# Usage:
#   list(APPEND CMAKE_MODULE_PATH "${CMAKE_SOURCE_DIR}/third_party/heimdall/cmake")
#   include(Heimdall)
#
#   heimdall_generate(
#       YAML        ${CMAKE_CURRENT_SOURCE_DIR}/protocol/protocol.yaml
#       OUTPUT_DIR  ${CMAKE_CURRENT_BINARY_DIR}/generated/protocol
#       LANG        cpp
#       HANDLERS    none   # none | stub | object (cpp only)
#   )
#
#   target_link_libraries(firmware PRIVATE heimdall_protocol)

cmake_minimum_required(VERSION 3.16)

if(DEFINED HEIMDALL_ROOT)
    set(_HEIMDALL_ROOT "${HEIMDALL_ROOT}")
elseif(DEFINED CMAKE_CURRENT_LIST_DIR)
    get_filename_component(_HEIMDALL_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
else()
    message(FATAL_ERROR "Heimdall.cmake: cannot determine HEIMDALL_ROOT")
endif()

set(HEIMDALL_ROOT "${_HEIMDALL_ROOT}" CACHE PATH "Path to Heimdall checkout")

function(heimdall_get_version OUT_VAR)
    if(NOT EXISTS "${HEIMDALL_ROOT}/VERSION")
        message(FATAL_ERROR "Heimdall VERSION file not found in ${HEIMDALL_ROOT}")
    endif()
    file(READ "${HEIMDALL_ROOT}/VERSION" _version)
    string(STRIP "${_version}" _version)
    set(${OUT_VAR} "${_version}" PARENT_SCOPE)
endfunction()

function(heimdall_version_at_least REQUIRED_VERSION)
    heimdall_get_version(_installed)
    if(_installed VERSION_LESS "${REQUIRED_VERSION}")
        message(FATAL_ERROR
            "Heimdall ${_installed} is too old, required >= ${REQUIRED_VERSION}")
    endif()
endfunction()

function(heimdall_generate)
    set(options)
    set(oneValueArgs YAML OUTPUT_DIR LANG HANDLERS MIN_VERSION CXX_STANDARD)
    set(multiValueArgs)
    cmake_parse_arguments(ARG "${options}" "${oneValueArgs}" "${multiValueArgs}" ${ARGN})

    if(NOT ARG_YAML)
        message(FATAL_ERROR "heimdall_generate: YAML is required")
    endif()
    if(NOT ARG_OUTPUT_DIR)
        message(FATAL_ERROR "heimdall_generate: OUTPUT_DIR is required")
    endif()
    if(NOT ARG_LANG)
        set(ARG_LANG cpp)
    endif()
    if(NOT ARG_HANDLERS)
        set(ARG_HANDLERS none)
    endif()
    if(NOT ARG_CXX_STANDARD)
        set(ARG_CXX_STANDARD 17)
    endif()
    if(ARG_MIN_VERSION)
        heimdall_version_at_least("${ARG_MIN_VERSION}")
    endif()
    if(NOT ARG_LANG MATCHES "^(cpp|c)$")
        message(FATAL_ERROR "heimdall_generate: LANG must be cpp or c (got '${ARG_LANG}')")
    endif()
    if(NOT ARG_HANDLERS MATCHES "^(none|stub|object)$")
        message(FATAL_ERROR "heimdall_generate: HANDLERS must be none, stub, or object (got '${ARG_HANDLERS}')")
    endif()
    if(ARG_HANDLERS STREQUAL "object" AND NOT ARG_LANG STREQUAL "cpp")
        message(FATAL_ERROR "heimdall_generate: HANDLERS object requires LANG cpp")
    endif()

    find_package(Python3 REQUIRED COMPONENTS Interpreter)

    get_filename_component(_yaml_abs "${ARG_YAML}" ABSOLUTE)
    get_filename_component(_output_abs "${ARG_OUTPUT_DIR}" ABSOLUTE)
    set(_manifest "${_output_abs}/heimdall_targets.cmake")

    set(_generate_cmd
        "${Python3_EXECUTABLE}" "${HEIMDALL_ROOT}/generate.py" generate
        --yaml "${_yaml_abs}"
        --lang "${ARG_LANG}"
        --output "${_output_abs}"
        --handlers "${ARG_HANDLERS}"
    )

    # The YAML and generator both determine the source list, so refresh the
    # manifest during configure, before CMake constructs the target.
    file(GLOB_RECURSE _generator_inputs CONFIGURE_DEPENDS
        "${HEIMDALL_ROOT}/generators/*.py" "${HEIMDALL_ROOT}/generators/*.j2")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${_yaml_abs}" "${HEIMDALL_ROOT}/generate.py" ${_generator_inputs})
    set(_previous_outputs)
    if(EXISTS "${_manifest}")
        include("${_manifest}")
        set(_previous_outputs ${HEIMDALL_PROTOCOL_OUTPUTS})
        # Older manifests listed only sources. Recover their generated handler
        # declaration as well when upgrading an existing C++ build directory.
        if(NOT _previous_outputs)
            set(_previous_outputs ${HEIMDALL_PROTOCOL_SOURCES})
            if(HEIMDALL_GENERATED_LANG STREQUAL "cpp")
                list(APPEND _previous_outputs "${HEIMDALL_INCLUDE_DIR}/handlers.h")
            endif()
        endif()
    endif()
    execute_process(COMMAND ${_generate_cmd}
        WORKING_DIRECTORY "${HEIMDALL_ROOT}" RESULT_VARIABLE _gen_result)
    if(NOT _gen_result EQUAL 0)
        message(FATAL_ERROR "Heimdall generation failed during configure")
    endif()
    include("${_manifest}")
    foreach(_old IN LISTS _previous_outputs)
        file(RELATIVE_PATH _relative "${_output_abs}" "${_old}")
        if(_relative MATCHES "^(include|src)/[^/]+$" AND NOT _old IN_LIST HEIMDALL_PROTOCOL_OUTPUTS)
            file(REMOVE "${_old}")
        endif()
    endforeach()

    # Also recover missing generated files without requiring a clean configure.
    add_custom_command(OUTPUT ${HEIMDALL_PROTOCOL_OUTPUTS}
        COMMAND ${_generate_cmd} WORKING_DIRECTORY "${HEIMDALL_ROOT}"
        COMMENT "Restoring generated ${ARG_LANG} protocol" VERBATIM)
    add_custom_target(heimdall_generate_files DEPENDS ${HEIMDALL_PROTOCOL_OUTPUTS})
    add_library(heimdall_protocol STATIC ${HEIMDALL_PROTOCOL_SOURCES})
    add_dependencies(heimdall_protocol heimdall_generate_files)
    target_include_directories(heimdall_protocol PUBLIC "${HEIMDALL_INCLUDE_DIR}")
    if(ARG_LANG STREQUAL "cpp")
        target_compile_features(heimdall_protocol PUBLIC cxx_std_${ARG_CXX_STANDARD})
    else()
        set_target_properties(heimdall_protocol PROPERTIES C_STANDARD 99)
    endif()
    set_target_properties(heimdall_protocol PROPERTIES FOLDER "Heimdall")

    set(HEIMDALL_GENERATED_TARGET heimdall_protocol PARENT_SCOPE)
    set(HEIMDALL_GENERATED_DIR "${_output_abs}" PARENT_SCOPE)
endfunction()
