#include "handlers.h"

namespace hm::demo {

requests::Version::Result handle(const requests::Version& request) {
    (void)request;
    telemetry::Version response{};
    response.version.major = 1;
    response.version.minor = 0;
    response.version.patch = 0;
    return response;
}

commands::Reset::Result handle(const commands::Reset::Params& request) {
    (void)request;
    return Ok{};
}

} // namespace hm::demo
