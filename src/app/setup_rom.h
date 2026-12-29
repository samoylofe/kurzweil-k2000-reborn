#pragma once
// Puts the K2VX setup ROM's programs 600-999 (Contemporary, VX, Orchestral) into another setup ROM.
// In memory only: the files on disk are never touched.
#include <cstdint>
#include <vector>

#include "k2/machine.h"

namespace k2::app {

// roms.setupHi/Lo (v1.2TS or the K2VP's v6.0) gets the programs and setups 600-999 of K2VX v5.00, with their keymaps, samples and effects
// under free numbers; its own objects stay as they are.
void addExpansionPrograms(Roms& roms, const std::vector<uint8_t>& vxHi, const std::vector<uint8_t>& vxLo);

}  // namespace k2::app
