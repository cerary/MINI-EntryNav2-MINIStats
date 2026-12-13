// Reusable zero-churn RGBA->PNG encoder (Level-1 LZ77 DEFLATE) for 1280x480 EntryNav2 canvas.
// Uses Z_DEFAULT_STRATEGY instead of Z_RLE: Z_RLE only compresses distance-1 byte runs, so 4-byte
// RGBA translucent panels blow past EntryNav2's 1 MiB image ceiling (>1.05 MiB on Page 1), whereas
// Z_DEFAULT_STRATEGY compresses all 4 pages to ~72-169 KB (6-9x smaller) at level 1.
#ifndef MINI_STATS_PNG_HPP
#define MINI_STATS_PNG_HPP

#include <stdint.h>
#include <string.h>
#include <zlib.h>

namespace mstats {

enum {
    kCanvasW   = 1280,
    kCanvasH   = 480,
    kRowBytes  = kCanvasW * 4,
    kRawBytes  = (kRowBytes + 1) * kCanvasH,
    kMaxPng    = kRawBytes + kRawBytes / 100 + 2048
};

inline void pngBe32(unsigned char* p, uint32_t n) {
    p[0] = static_cast<unsigned char>(n >> 24);
    p[1] = static_cast<unsigned char>(n >> 16);
    p[2] = static_cast<unsigned char>(n >> 8);
    p[3] = static_cast<unsigned char>(n);
}

inline void pngChunk(unsigned char* p, const char* type, unsigned len) {
    pngBe32(p, len);
    memcpy(p + 4, type, 4);
    pngBe32(p + 8 + len, static_cast<uint32_t>(crc32(0, p + 4, len + 4)));
}

class PngEncoder {
public:
    PngEncoder() : ready_(false) { memset(&z_, 0, sizeof(z_)); }
    ~PngEncoder() { release(); }

    void release() {
        if (ready_) {
            deflateEnd(&z_);
            ready_ = false;
        }
    }

    unsigned encode(const unsigned char* rgba, unsigned char* dst) {
        memcpy(dst, "\211PNG\r\n\032\n", 8);
        unsigned char* h = dst + 16;
        pngBe32(h, kCanvasW);
        pngBe32(h + 4, kCanvasH);
        h[8] = 8; h[9] = 6; h[10] = 0; h[11] = 0; h[12] = 0;
        pngChunk(dst + 8, "IHDR", 13);

        if (!ready_) {
            memset(&z_, 0, sizeof(z_));
            if (deflateInit2(&z_, 1, Z_DEFLATED, 15, 8, Z_DEFAULT_STRATEGY) != Z_OK) return 0;
            ready_ = true;
        } else if (deflateReset(&z_) != Z_OK) {
            release();
            memset(&z_, 0, sizeof(z_));
            if (deflateInit2(&z_, 1, Z_DEFLATED, 15, 8, Z_DEFAULT_STRATEGY) != Z_OK) return 0;
            ready_ = true;
        }

        z_.next_out = dst + 41;
        z_.avail_out = kMaxPng - 57;
        unsigned char line[kRowBytes + 1];
        line[0] = 0;
        int rc = Z_OK;
        for (int y = 0; y < kCanvasH && rc == Z_OK; ++y) {
            memcpy(line + 1, rgba + y * kRowBytes, kRowBytes);
            z_.next_in = line;
            z_.avail_in = sizeof(line);
            rc = deflate(&z_, y + 1 == kCanvasH ? Z_FINISH : Z_NO_FLUSH);
            if (z_.avail_in) {
                rc = Z_BUF_ERROR;
                break;
            }
        }
        unsigned n = static_cast<unsigned>(z_.total_out);
        if (rc != Z_STREAM_END) {
            release();
            return 0;
        }
        pngChunk(dst + 33, "IDAT", n);
        pngChunk(dst + 45 + n, "IEND", 0);
        return n + 57;
    }

private:
    z_stream z_;
    bool     ready_;
};

} // namespace mstats

#endif // MINI_STATS_PNG_HPP
