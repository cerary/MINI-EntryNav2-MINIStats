// Emit 1:1 production C++98 1280x480 RGBA PNGs for offline visual audit of all 4 pages & edge cases.
#include "stats_client.hpp"
#include "stats_draw.hpp"
#include "stats_png.hpp"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern "C" {
#include "stats_state.h"
}

using namespace mstats;

static void writePng(const char* outDir, const char* name, int pageIdx, const StatsSnapshot& s) {
    static unsigned char rgba[kCanvasW * kCanvasH * 4];
    static unsigned char png[kMaxPng];
    static PngEncoder enc;

    drawPage(pageIdx, s, rgba);
    unsigned len = enc.encode(rgba, png);
    assert(len > 100);

    char path[512];
    snprintf(path, sizeof(path), "%s/%s", outDir, name);
    FILE* f = fopen(path, "wb");
    assert(f != NULL);
    assert(fwrite(png, 1, len, f) == len);
    fclose(f);
    printf("Rendered %s (%u bytes)\n", path, len);
}

static StatsSnapshot makeSceneSnap(const char* scene) {
    StatsState c_st;
    stats_state_load_mock(&c_st, scene, 10000ULL);
    c_st.most_connected = 1;
    char text[16384];
    size_t n = stats_serialize_snapshot(&c_st, 10000ULL, text, sizeof(text));
    assert(n > 0);
    StatsSnapshot s;
    assert(parseSnapshotText(text, s));
    return s;
}

int main(int argc, char** argv) {
    const char* outDir = (argc > 1) ? argv[1] : "./build/preview";
    resetMissingGlyphCount();

    StatsSnapshot sIdle   = makeSceneSnap("idle");
    StatsSnapshot sBoost  = makeSceneSnap("boost");
    StatsSnapshot sIgnOff = makeSceneSnap("ign_off");

    // 4 main pages (idle)
    writePng(outDir, "p1_idle.png", 0, sIdle);
    writePng(outDir, "p2_idle.png", 1, sIdle);
    writePng(outDir, "p3_idle.png", 2, sIdle);
    writePng(outDir, "p4_idle_locked.png", 3, sIdle);

    // Edge cases
    writePng(outDir, "p1_boost.png", 0, sBoost);
    writePng(outDir, "p1_ign_off.png", 0, sIgnOff);
    writePng(outDir, "p4_ign_off_unlocked.png", 3, sIgnOff);

    // Offline state
    StatsSnapshot sOff;
    sOff.workerOnline = false;
    writePng(outDir, "p1_offline.png", 0, sOff);
    writePng(outDir, "p3_offline.png", 2, sOff);

    // MIL Warning + worst-case max-width digits
    StatsSnapshot sWorst = sBoost;
    sWorst.rpm.set(6850);
    sWorst.boostRelBar.set(1.48);
    sWorst.boostAbsKpa.set(249.8);
    sWorst.ambKpa.set(101.3);
    sWorst.oilPressBar.set(5.42);
    sWorst.railPressBar.set(248.6);
    sWorst.batteryV.set(11.85);
    sWorst.oilTempC.set(126);
    sWorst.coolantC.set(114.8);
    sWorst.iatC.set(78.5);
    sWorst.catTempC.set(892);
    sWorst.afrAct.set(11.42);
    sWorst.lambdaAct.set(0.777);
    sWorst.ignTimingDeg.set(-12.5);
    sWorst.stftPct.set(-14.8);
    sWorst.ltftPct.set(+18.4);
    sWorst.mafGps.set(184.62);
    sWorst.loadPct.set(99);
    sWorst.milOn = true;
    sWorst.obdDtcCount = 3;
    sWorst.readinessRdy = 0x5F; // 2 monitors pending
    writePng(outDir, "p1_worstcase.png", 0, sWorst);
    writePng(outDir, "p2_mil_warn.png", 1, sWorst);

    // Polling disabled (0 MOST traffic, interlock locked even at ign_off)
    StatsSnapshot sPollOff = sIgnOff;
    sPollOff.pollingEnabled = false;
    sPollOff.mostConnected = false;
    sPollOff.canClear = false;
    writePng(outDir, "p4_polling_off.png", 3, sPollOff);

    unsigned miss = missingGlyphCount();
    printf("Total missing glyphs across 12 production PNG renders: %u\n", miss);
    assert(miss == 0);
    return 0;
}
