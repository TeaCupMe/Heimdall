/**
 * Device-side handlers for sensor_node protocol.
 * Not overwritten by the generator (HANDLERS none).
 */
#include "handlers.h"

#include <cstdio>

namespace hm::sensor_node {

namespace {

uint32_t g_interval_ms = 1000;
bool g_reset_requested = false;

} // namespace

requests::DeviceInfo::Result handle(const requests::DeviceInfo& request) {
    (void)request;
    telemetry::DeviceInfo response{};
    response.module = 1;  // hardware revision
    return response;
}

commands::Reset::Result handle(const commands::Reset::Params& request) {
    (void)request;
    g_reset_requested = true;
    std::printf("  [handler] Reset\n");
    return Ok{};
}

commands::ReadSample::Result handle(const commands::ReadSample::Params& request) {
    (void)request;
    commands::ReadSample::Response response{};
    response.sample.temperature = 23.5f;
    response.sample.humidity = 48.0f;
    std::printf("  [handler] ReadSample -> T=%.1f H=%.1f\n",
                static_cast<double>(response.sample.temperature),
                static_cast<double>(response.sample.humidity));
    return response;
}

commands::SetInterval::Result handle(const commands::SetInterval::Params& request) {
    g_interval_ms = request.interval_ms;
    std::printf("  [handler] SetInterval -> %u ms\n", static_cast<unsigned>(g_interval_ms));
    return Ok{};
}

} // namespace hm::sensor_node
