/**
 * Fake accelerometer that inherits hm::fake_accel::Protocol (handlers=object).
 * Demonstrates IntroSatLib-style wiring without a proxy Protocol instance.
 */
#include "protocol.h"

#include <cstdio>

namespace hm::fake_accel {

class FakeAccelerometer : public Protocol {
public:
    float x = 0.1f;
    float y = -0.2f;
    float z = 9.8f;
    uint8_t scale = 0;

    requests::Axes::Result handle(const requests::Axes& request) override {
        (void)request;
        telemetry::Axes response{};
        response.axes.x = x;
        response.axes.y = y;
        response.axes.z = z;
        return response;
    }

    commands::SetScale::Result handle(const commands::SetScale::Params& request) override {
        scale = request.scale;
        std::printf("  [device] SetScale -> %u\n", static_cast<unsigned>(scale));
        return Ok{};
    }

    commands::SoftReset::Result handle(const commands::SoftReset::Params& request) override {
        (void)request;
        x = 0.0f;
        y = 0.0f;
        z = 0.0f;
        scale = 0;
        std::printf("  [device] SoftReset\n");
        return Ok{};
    }
};

} // namespace hm::fake_accel

namespace {

void dump_reply(const char* label, const uint8_t* reply, size_t n) {
    std::printf("  %s: %zu bytes [", label, n);
    for (size_t i = 0; i < n; ++i) {
        std::printf("%02X%s", reply[i], (i + 1 < n) ? " " : "");
    }
    std::printf("]\n");
}

} // namespace

int main() {
    using namespace hm::fake_accel;

    FakeAccelerometer device;
    {
        FakeAccelerometer first;
        auto first_callback = first.bind();
        if (!first_callback || first.bind() != first_callback || device.bind() != nullptr) {
            return 1;
        }
        uint8_t out[Protocol::kMaxReplyFrameSize]{};
        const uint8_t set_scale[] = {commands::SetScale::CODE, 1};
        if (!first_callback(set_scale, sizeof(set_scale), out, sizeof(out)) ||
            first.scale != 1 || device.scale != 0) {
            return 1;
        }
    }
    Protocol::ProcessFn process = device.bind();  // HeimdallHub::add_local(ep, process)
    if (!process) {
        return 1;
    }

    std::printf("device-wrapper example (handlers=object)\n");
    std::printf("Max reply frame: %zu bytes\n", Protocol::kMaxReplyFrameSize);

    uint8_t reply[Protocol::kMaxReplyFrameSize]{};

    {
        const uint8_t req[] = {commands::SoftReset::CODE};
        const size_t n = process(req, sizeof(req), reply, sizeof(reply));
        dump_reply("SoftReset", reply, n);
        if (n < 2 || reply[1] != 0) {
            return 1;
        }
    }

    {
        uint8_t req[2] = {commands::SetScale::CODE, 2};
        const size_t n = process(req, sizeof(req), reply, sizeof(reply));
        dump_reply("SetScale", reply, n);
        if (n < 2 || reply[1] != 0 || device.scale != 2) {
            return 1;
        }
    }

    {
        device.x = 1.5f;
        device.y = 2.5f;
        device.z = 3.5f;
        const uint8_t req[] = {requests::Axes::CODE};
        const size_t n = process(req, sizeof(req), reply, sizeof(reply));
        dump_reply("Axes", reply, n);
        if (n < 2 || reply[1] != 0) {
            return 1;
        }
    }

    {
        const uint8_t req[] = {descriptor::kInfoCode};
        const size_t n = process(req, sizeof(req), reply, sizeof(reply));
        dump_reply("HPD Info", reply, n);
        if (n < 11 || reply[0] != descriptor::kInfoCode || reply[1] != 0) {
            return 1;
        }
    }

    std::printf("All demos OK\n");
    return 0;
}
