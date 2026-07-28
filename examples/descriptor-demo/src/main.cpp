/**
 * Firmware-side demo:
 *  - handle application commands through Protocol::process
 *  - serve embedded HPD via reserved meta-commands 0xFE / 0xFF
 *
 * Host tools download the blob with the same framing (see run_demo.py).
 */
#include "pack.h"
#include "protocol.h"
#include "protocol_descriptor.h"

#include <cstdio>
#include <cstring>
#include <vector>

namespace {

using Protocol = hm::sensor_node::Protocol;
namespace desc = hm::sensor_node::descriptor;
namespace commands = hm::sensor_node::commands;
namespace requests = hm::sensor_node::requests;
namespace types = hm::sensor_node::types;

using hm::sensor_node::pack_uint32;
using hm::sensor_node::unpack_uint32;

size_t process_frame(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    return Protocol::process(in, in_len, out, out_len);
}

void dump_reply(const char* label, const uint8_t* reply, size_t n) {
    std::printf("  %s: %zu bytes [", label, n);
    for (size_t i = 0; i < n; ++i) {
        std::printf("%02X%s", reply[i], (i + 1 < n) ? " " : "");
    }
    std::printf("]\n");
}

bool demo_application_commands() {
    std::printf("\n== Application commands ==\n");
    uint8_t reply[Protocol::kMaxReplyFrameSize]{};

    // DeviceInfo telemetry request (code 0)
    {
        const uint8_t req[] = {requests::DeviceInfo::CODE};
        const size_t n = process_frame(req, sizeof(req), reply, sizeof(reply));
        dump_reply("DeviceInfo", reply, n);
        if (n < 3 || reply[1] != 0) {
            return false;
        }
    }

    // Reset (code 1, no params)
    {
        const uint8_t req[] = {commands::Reset::CODE};
        const size_t n = process_frame(req, sizeof(req), reply, sizeof(reply));
        dump_reply("Reset", reply, n);
        if (n < 2 || reply[1] != 0) {
            return false;
        }
    }

    // SetInterval (code 3 + uint32 LE)
    {
        uint8_t req[1 + 4] = {commands::SetInterval::CODE};
        pack_uint32(250, req + 1);
        const size_t n = process_frame(req, sizeof(req), reply, sizeof(reply));
        dump_reply("SetInterval", reply, n);
        if (n < 2 || reply[1] != 0) {
            return false;
        }
    }

    // ReadSample (code 2)
    {
        const uint8_t req[] = {commands::ReadSample::CODE};
        const size_t n = process_frame(req, sizeof(req), reply, sizeof(reply));
        dump_reply("ReadSample", reply, n);
        if (n < 2 + types::Sample::kWireSize || reply[1] != 0) {
            return false;
        }
    }

    return true;
}

bool demo_descriptor_fetch() {
    std::printf("\n== HPD meta-commands (0xFE / 0xFF) ==\n");
    uint8_t reply[Protocol::kMaxReplyFrameSize]{};

    // Info: [0xFE]
    const uint8_t info_req[] = {desc::kInfoCode};
    size_t n = process_frame(info_req, sizeof(info_req), reply, sizeof(reply));
    dump_reply("Info", reply, n);
    if (n < 11 || reply[0] != desc::kInfoCode || reply[1] != 0) {
        std::printf("  ERROR: info response invalid\n");
        return false;
    }

    const uint32_t total_size = unpack_uint32(reply + 2);
    const uint32_t crc32 = unpack_uint32(reply + 6);
    const uint8_t format = reply[10];
    std::printf("  total=%u bytes, crc32=0x%08X, format=v%u\n",
                static_cast<unsigned>(total_size),
                static_cast<unsigned>(crc32),
                static_cast<unsigned>(format));

    if (total_size != desc::kProtocolDescriptorSize ||
        crc32 != desc::kProtocolDescriptorCrc32 ||
        format != desc::kFormatVersion) {
        std::printf("  ERROR: info does not match embedded constants\n");
        return false;
    }

    // Chunks: [0xFF][offset u32][max_len u8]
    std::vector<uint8_t> blob(total_size);
    uint32_t offset = 0;
    while (offset < total_size) {
        uint8_t req[6] = {desc::kChunkCode};
        pack_uint32(offset, req + 1);
        req[5] = 32;  // request up to 32 payload bytes per chunk
        n = process_frame(req, sizeof(req), reply, sizeof(reply));
        if (n < 7 || reply[0] != desc::kChunkCode || reply[1] != 0) {
            std::printf("  ERROR: chunk response invalid at offset %u\n",
                        static_cast<unsigned>(offset));
            return false;
        }
        const uint32_t chunk_offset = unpack_uint32(reply + 2);
        const uint8_t chunk_len = reply[6];
        if (chunk_offset != offset || chunk_len == 0 || 7 + chunk_len > n) {
            std::printf("  ERROR: bad chunk metadata\n");
            return false;
        }
        std::memcpy(blob.data() + offset, reply + 7, chunk_len);
        offset += chunk_len;
    }

    if (std::memcmp(blob.data(), desc::kProtocolDescriptor, total_size) != 0) {
        std::printf("  ERROR: reconstructed blob differs from flash array\n");
        return false;
    }
    std::printf("  reconstructed HPD: %u bytes, matches flash\n",
                static_cast<unsigned>(total_size));
    return true;
}

} // namespace

int main() {
    using namespace hm::sensor_node;

    std::printf("sensor_node firmware (descriptor demo)\n");
    std::printf("HPD in flash: %zu bytes, CRC32=0x%08X\n",
                desc::kProtocolDescriptorSize,
                desc::kProtocolDescriptorCrc32);
    std::printf("Meta-commands: info=0x%02X chunk=0x%02X format=v%u\n",
                desc::kInfoCode,
                desc::kChunkCode,
                desc::kFormatVersion);
    std::printf("Max reply frame: %zu bytes\n", Protocol::kMaxReplyFrameSize);

    if (!demo_application_commands()) {
        std::printf("Application command demo failed\n");
        return 1;
    }
    if (!demo_descriptor_fetch()) {
        std::printf("HPD fetch demo failed\n");
        return 1;
    }

    std::printf("\nAll demos OK\n");
    return 0;
}
