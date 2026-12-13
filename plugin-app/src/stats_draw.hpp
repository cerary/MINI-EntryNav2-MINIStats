// Native 1280x480 RGBA8888 software renderer for MINI Stats (Plan B, C++98).
#ifndef MINI_STATS_DRAW_HPP
#define MINI_STATS_DRAW_HPP

#include "stats_client.hpp"

namespace mstats {

// Render pageIdx (0=Engine Core, 1=Fuel/Emissions, 2=All 6 ECUs, 3=Clear & Control)
// into a 1280x480x4 straight RGBA buffer.
void drawPage(int pageIdx, const StatsSnapshot& s, unsigned char* rgba);

// Diagnostic counter: number of missing glyph lookups during drawPage() calls (for host audit).
unsigned missingGlyphCount();
void resetMissingGlyphCount();

} // namespace mstats

#endif // MINI_STATS_DRAW_HPP
