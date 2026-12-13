// Non-blocking AF_UNIX IPC client (strict total deadline) & snapshot parser for MiniStatsApp (C++98).
#ifndef MINI_STATS_CLIENT_HPP
#define MINI_STATS_CLIENT_HPP

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

namespace mstats {

static const char* const kStatsSockPath = "/tmp/mini_stats.sock";

inline uint64_t monoMsNow() {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0) {
        return static_cast<uint64_t>(ts.tv_sec) * 1000ULL +
               static_cast<uint64_t>(ts.tv_nsec / 1000000L);
    }
    return static_cast<uint64_t>(time(NULL)) * 1000ULL;
}

struct MetricVal {
    bool   valid;
    double val;
    MetricVal() : valid(false), val(0.0) {}
    void set(double v) { valid = true; val = v; }
    void clear() { valid = false; val = 0.0; }
};

struct DtcItem {
    uint32_t code;
    uint8_t  status;
};

enum { kMaxDtcsPerEcu = 32 };

struct EcuInfo {
    uint8_t  addr;
    char     name[12];
    bool     online;
    uint8_t  session;
    unsigned respMs;
    unsigned totalDtcs;
    unsigned activeDtcs;
    int      scanErr;
    uint8_t  scanNrc;
    unsigned storedDtcs;
    DtcItem  dtcs[kMaxDtcsPerEcu];
};

struct StatsSnapshot {
    bool     workerOnline;
    bool     pollingEnabled;
    int      activePage;
    bool     mostConnected;
    bool     mockMode;
    unsigned latencyMs;
    bool     canClear;

    MetricVal rpm;
    MetricVal speedKmh;
    MetricVal ambKpa;
    MetricVal boostAbsKpa;
    MetricVal boostRelBar;
    MetricVal oilPressBar;
    MetricVal railPressBar;
    MetricVal batteryV;
    MetricVal oilTempC;
    MetricVal coolantC;
    MetricVal iatC;
    MetricVal catTempC;
    MetricVal lambdaAct;
    MetricVal afrAct;
    MetricVal ignTimingDeg;
    MetricVal stftPct;
    MetricVal ltftPct;
    MetricVal mafGps;
    MetricVal loadPct;
    MetricVal fuelRon;

    MetricVal cmdLambda;
    MetricVal o2FrontMa;
    MetricVal o2RearV;
    MetricVal fuelRateGps;
    MetricVal exhFlowKgh;
    MetricVal evapPurgePct;
    MetricVal tpsPct;
    MetricVal pedalDPct;
    MetricVal pedalEPct;
    MetricVal actualTrqPct;
    MetricVal refTrqNm;
    MetricVal fricTrqPct;
    MetricVal ecuOdoKm;
    MetricVal runTimeS;
    MetricVal clrDistKm;
    MetricVal clrWarmups;
    MetricVal milDistKm;

    bool     readinessValid;
    bool     milOn;
    unsigned obdDtcCount;
    uint8_t  readinessSup;
    uint8_t  readinessRdy;

    char     dmeSupplier[32];
    char     egsSupplier[32];
    char     egsHwId[32];

    bool     scanDone;
    bool     scanInProgress;
    unsigned scanTotalMs;
    unsigned ecuOnlineCount;
    unsigned dtcTotalCount;
    unsigned dtcActiveCount;
    EcuInfo  ecus[6];

    bool     hasLastClear;
    char     lastClearSummary[128];

    // Selected target ECU index (0..5) on Page 4 / Control
    int      selectedEcuIdx;

    StatsSnapshot() { clear(); }

    void clear() {
        memset(this, 0, sizeof(*this));
        pollingEnabled = true;
        activePage = -1;
        selectedEcuIdx = 1; // default EGS (0x18)
        snprintf(dmeSupplier, sizeof(dmeSupplier), "--");
        snprintf(egsSupplier, sizeof(egsSupplier), "--");
        snprintf(egsHwId, sizeof(egsHwId), "--");
        static const uint8_t addrs[6] = {0x12, 0x18, 0x29, 0x40, 0x60, 0x63};
        static const char* names[6] = {"DME", "EGS", "DSC", "BDC", "KOMBI", "HU"};
        for (int i = 0; i < 6; ++i) {
            ecus[i].addr = addrs[i];
            snprintf(ecus[i].name, sizeof(ecus[i].name), "%s", names[i]);
        }
    }

    uint32_t contentHash() const {
        const unsigned char* p = reinterpret_cast<const unsigned char*>(this);
        uint32_t h = 2166136261u;
        for (size_t i = 0; i < sizeof(*this); ++i) {
            h ^= p[i];
            h *= 16777619u;
        }
        return h;
    }
};

inline void parseMetric(const char* v, MetricVal& m) {
    if (!v || strcmp(v, "NA") == 0) {
        m.clear();
        return;
    }
    char* end = NULL;
    double d = strtod(v, &end);
    if (end && end != v) {
        m.set(d);
    } else {
        m.clear();
    }
}

inline bool parseSnapshotText(const char* text, StatsSnapshot& out) {
    int prevSel = out.selectedEcuIdx;
    out.clear();
    out.selectedEcuIdx = (prevSel >= 0 && prevSel < 6) ? prevSel : 1;
    if (!text || strncmp(text, "OK SNAPSHOT", 11) != 0) {
        return false;
    }
    out.workerOnline = true;

    const char* p = text;
    while (*p) {
        const char* nl = strchr(p, '\n');
        size_t len = nl ? static_cast<size_t>(nl - p) : strlen(p);
        char line[256];
        if (len >= sizeof(line)) len = sizeof(line) - 1;
        memcpy(line, p, len);
        line[len] = '\0';
        while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == ' ')) {
            line[--len] = '\0';
        }
        p = nl ? (nl + 1) : (p + strlen(p));

        if (strcmp(line, "END") == 0) break;
        char* eq = strchr(line, '=');
        if (!eq) continue;
        *eq = '\0';
        const char* k = line;
        const char* v = eq + 1;

        if (strcmp(k, "POLLING") == 0) out.pollingEnabled = (atoi(v) != 0);
        else if (strcmp(k, "PAGE") == 0) out.activePage = atoi(v);
        else if (strcmp(k, "MOST_CONNECTED") == 0) out.mostConnected = (atoi(v) != 0);
        else if (strcmp(k, "MOCK") == 0) out.mockMode = (atoi(v) != 0);
        else if (strcmp(k, "LATENCY_MS") == 0) out.latencyMs = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strcmp(k, "CAN_CLEAR") == 0) out.canClear = (atoi(v) != 0);
        else if (strcmp(k, "RPM") == 0) parseMetric(v, out.rpm);
        else if (strcmp(k, "SPEED_KMH") == 0) parseMetric(v, out.speedKmh);
        else if (strcmp(k, "AMB_KPA") == 0) parseMetric(v, out.ambKpa);
        else if (strcmp(k, "BOOST_ABS_KPA") == 0) parseMetric(v, out.boostAbsKpa);
        else if (strcmp(k, "BOOST_REL_BAR") == 0) parseMetric(v, out.boostRelBar);
        else if (strcmp(k, "OIL_PRESS_BAR") == 0) parseMetric(v, out.oilPressBar);
        else if (strcmp(k, "RAIL_PRESS_BAR") == 0) parseMetric(v, out.railPressBar);
        else if (strcmp(k, "BATTERY_V") == 0) parseMetric(v, out.batteryV);
        else if (strcmp(k, "OIL_TEMP_C") == 0) parseMetric(v, out.oilTempC);
        else if (strcmp(k, "COOLANT_C") == 0) parseMetric(v, out.coolantC);
        else if (strcmp(k, "IAT_C") == 0) parseMetric(v, out.iatC);
        else if (strcmp(k, "CAT_TEMP_C") == 0) parseMetric(v, out.catTempC);
        else if (strcmp(k, "LAMBDA_ACT") == 0) parseMetric(v, out.lambdaAct);
        else if (strcmp(k, "AFR_ACT") == 0) parseMetric(v, out.afrAct);
        else if (strcmp(k, "IGN_TIMING_DEG") == 0) parseMetric(v, out.ignTimingDeg);
        else if (strcmp(k, "STFT_PCT") == 0) parseMetric(v, out.stftPct);
        else if (strcmp(k, "LTFT_PCT") == 0) parseMetric(v, out.ltftPct);
        else if (strcmp(k, "MAF_GPS") == 0) parseMetric(v, out.mafGps);
        else if (strcmp(k, "LOAD_PCT") == 0) parseMetric(v, out.loadPct);
        else if (strcmp(k, "FUEL_RON") == 0) parseMetric(v, out.fuelRon);
        else if (strcmp(k, "CMD_LAMBDA") == 0) parseMetric(v, out.cmdLambda);
        else if (strcmp(k, "O2_FRONT_MA") == 0) parseMetric(v, out.o2FrontMa);
        else if (strcmp(k, "O2_REAR_V") == 0) parseMetric(v, out.o2RearV);
        else if (strcmp(k, "FUEL_RATE_GPS") == 0) parseMetric(v, out.fuelRateGps);
        else if (strcmp(k, "EXH_FLOW_KGH") == 0) parseMetric(v, out.exhFlowKgh);
        else if (strcmp(k, "EVAP_PURGE_PCT") == 0) parseMetric(v, out.evapPurgePct);
        else if (strcmp(k, "TPS_PCT") == 0) parseMetric(v, out.tpsPct);
        else if (strcmp(k, "PEDAL_D_PCT") == 0) parseMetric(v, out.pedalDPct);
        else if (strcmp(k, "PEDAL_E_PCT") == 0) parseMetric(v, out.pedalEPct);
        else if (strcmp(k, "ACTUAL_TRQ_PCT") == 0) parseMetric(v, out.actualTrqPct);
        else if (strcmp(k, "REF_TRQ_NM") == 0) parseMetric(v, out.refTrqNm);
        else if (strcmp(k, "FRIC_TRQ_PCT") == 0) parseMetric(v, out.fricTrqPct);
        else if (strcmp(k, "ECU_ODO_KM") == 0) parseMetric(v, out.ecuOdoKm);
        else if (strcmp(k, "RUN_TIME_S") == 0) parseMetric(v, out.runTimeS);
        else if (strcmp(k, "CLR_DIST_KM") == 0) parseMetric(v, out.clrDistKm);
        else if (strcmp(k, "CLR_WARMUPS") == 0) parseMetric(v, out.clrWarmups);
        else if (strcmp(k, "MIL_DIST_KM") == 0) parseMetric(v, out.milDistKm);
        else if (strcmp(k, "READINESS_VALID") == 0) out.readinessValid = (atoi(v) != 0);
        else if (strcmp(k, "MIL_ON") == 0) out.milOn = (atoi(v) != 0);
        else if (strcmp(k, "OBD_DTC_COUNT") == 0) out.obdDtcCount = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strcmp(k, "READINESS_SUP") == 0) out.readinessSup = static_cast<uint8_t>(strtoul(v, NULL, 0));
        else if (strcmp(k, "READINESS_RDY") == 0) out.readinessRdy = static_cast<uint8_t>(strtoul(v, NULL, 0));
        else if (strcmp(k, "DME_SUPPLIER") == 0) snprintf(out.dmeSupplier, sizeof(out.dmeSupplier), "%s", v);
        else if (strcmp(k, "EGS_SUPPLIER") == 0) snprintf(out.egsSupplier, sizeof(out.egsSupplier), "%s", v);
        else if (strcmp(k, "EGS_HW_ID") == 0) snprintf(out.egsHwId, sizeof(out.egsHwId), "%s", v);
        else if (strcmp(k, "SCAN_DONE") == 0) out.scanDone = (atoi(v) != 0);
        else if (strcmp(k, "SCAN_IN_PROGRESS") == 0) out.scanInProgress = (atoi(v) != 0);
        else if (strcmp(k, "SCAN_TOTAL_MS") == 0) out.scanTotalMs = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strcmp(k, "ECU_ONLINE") == 0) out.ecuOnlineCount = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strcmp(k, "DTC_TOTAL") == 0) out.dtcTotalCount = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strcmp(k, "DTC_ACTIVE") == 0) out.dtcActiveCount = static_cast<unsigned>(strtoul(v, NULL, 10));
        else if (strncmp(k, "ECU.", 4) == 0) {
            int idx = atoi(k + 4);
            if (idx >= 0 && idx < 6) {
                unsigned addr = 0, sess = 0, rms = 0, tot = 0, act = 0, nrc = 0;
                int onl = 0, serr = 0;
                char nm[12];
                nm[0] = '\0';
                if (sscanf(v, "%x,%11[^,],%d,%x,%u,%u,%u,%d,%x",
                           &addr, nm, &onl, &sess, &rms, &tot, &act, &serr, &nrc) == 9) {
                    EcuInfo& e = out.ecus[idx];
                    e.addr = static_cast<uint8_t>(addr);
                    snprintf(e.name, sizeof(e.name), "%s", nm);
                    e.online = (onl != 0);
                    e.session = static_cast<uint8_t>(sess);
                    e.respMs = rms;
                    e.totalDtcs = tot;
                    e.activeDtcs = act;
                    e.scanErr = serr;
                    e.scanNrc = static_cast<uint8_t>(nrc);
                }
            }
        } else if (strncmp(k, "DTC.", 4) == 0) {
            int idx = -1, slot = -1;
            if (sscanf(k + 4, "%d.%d", &idx, &slot) == 2 &&
                idx >= 0 && idx < 6 && slot >= 0 && slot < kMaxDtcsPerEcu) {
                unsigned code = 0, st = 0;
                if (sscanf(v, "%x:%x", &code, &st) == 2) {
                    EcuInfo& e = out.ecus[idx];
                    e.dtcs[slot].code = code;
                    e.dtcs[slot].status = static_cast<uint8_t>(st);
                    if (static_cast<unsigned>(slot + 1) > e.storedDtcs) {
                        e.storedDtcs = static_cast<unsigned>(slot + 1);
                    }
                }
            }
        } else if (strcmp(k, "LAST_CLEAR") == 0) {
            if (strcmp(v, "NONE") != 0) {
                out.hasLastClear = true;
                const char* c = v;
                int commas = 0;
                while (*c && commas < 5) {
                    if (*c == ',') commas++;
                    c++;
                }
                snprintf(out.lastClearSummary, sizeof(out.lastClearSummary), "%s",
                         commas == 5 ? c : v);
            }
        }
    }
    return true;
}

// Strictly wall-clock-bounded non-blocking AF_UNIX client.
// Total wait across connect + send + recv never exceeds timeoutMs.
inline bool sendWorkerCmd(const char* sockPath, const char* cmdLine,
                          char* respBuf, size_t respCap, int timeoutMs = 25) {
    if (!sockPath || !sockPath[0] || !cmdLine || !respBuf || respCap < 8) return false;
    respBuf[0] = '\0';
    if (timeoutMs < 1) timeoutMs = 1;

    const uint64_t deadline = monoMsNow() + static_cast<uint64_t>(timeoutMs);

    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return false;
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags >= 0) fcntl(fd, F_SETFL, flags | O_NONBLOCK);

    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    snprintf(addr.sun_path, sizeof(addr.sun_path), "%s", sockPath);

    int crc = connect(fd, reinterpret_cast<const struct sockaddr*>(&addr), sizeof(addr));
    if (crc < 0) {
        if (errno != EINPROGRESS && errno != EAGAIN) {
            close(fd);
            return false;
        }
        uint64_t now = monoMsNow();
        int rem = (now < deadline) ? static_cast<int>(deadline - now) : 0;
        if (rem <= 0) {
            close(fd);
            return false;
        }
        struct pollfd pfd;
        pfd.fd = fd;
        pfd.events = POLLOUT;
        pfd.revents = 0;
        if (poll(&pfd, 1, rem) <= 0 || !(pfd.revents & POLLOUT)) {
            close(fd);
            return false;
        }
        int so_err = 0;
        socklen_t slen = sizeof(so_err);
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &so_err, &slen) != 0 || so_err != 0) {
            close(fd);
            return false;
        }
    }

    size_t clen = strlen(cmdLine);
    int sendFlags = MSG_DONTWAIT;
#ifdef MSG_NOSIGNAL
    sendFlags |= MSG_NOSIGNAL;
#endif
    size_t sent = 0;
    while (sent < clen) {
        ssize_t wn = send(fd, cmdLine + sent, clen - sent, sendFlags);
        if (wn > 0) {
            sent += static_cast<size_t>(wn);
            continue;
        }
        if (wn < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) {
            uint64_t now = monoMsNow();
            int rem = (now < deadline) ? static_cast<int>(deadline - now) : 0;
            if (rem <= 0) {
                close(fd);
                return false;
            }
            struct pollfd wpfd;
            wpfd.fd = fd;
            wpfd.events = POLLOUT;
            wpfd.revents = 0;
            if (poll(&wpfd, 1, rem) <= 0) {
                close(fd);
                return false;
            }
            continue;
        }
        close(fd);
        return false;
    }

    size_t used = 0;
    while (used + 1 < respCap) {
        uint64_t now = monoMsNow();
        int rem = (now < deadline) ? static_cast<int>(deadline - now) : 0;
        if (rem <= 0) break;
        struct pollfd rpfd;
        rpfd.fd = fd;
        rpfd.events = POLLIN;
        rpfd.revents = 0;
        int pr = poll(&rpfd, 1, rem);
        if (pr <= 0) break;
        bool eof = false;
        while (used + 1 < respCap) {
            ssize_t rn = recv(fd, respBuf + used, respCap - 1 - used, MSG_DONTWAIT);
            if (rn > 0) {
                used += static_cast<size_t>(rn);
            } else if (rn == 0) {
                eof = true;
                break;
            } else {
                if (errno == EAGAIN || errno == EWOULDBLOCK) break;
                if (errno == EINTR) continue;
                eof = true;
                break;
            }
        }
        respBuf[used] = '\0';
        if (eof) break;
        if (strncmp(respBuf, "OK SNAPSHOT\n", 12) == 0) {
            if (strstr(respBuf, "\nEND\n") != NULL) break;
        } else if (memchr(respBuf, '\n', used) != NULL) {
            break;
        }
    }
    respBuf[used] = '\0';
    close(fd);
    return used > 0;
}

} // namespace mstats

#endif // MINI_STATS_CLIENT_HPP
