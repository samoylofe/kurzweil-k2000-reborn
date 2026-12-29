#include "app/setup_rom.h"

#include <algorithm>
#include <map>
#include <set>
#include <utility>

namespace k2::app {
namespace {
// Only ROMs known by their content come here (rom_id), so offsets in them are trusted.
// Image: the two halves interleaved. At 4 the end of the objects + 4, at 32 minus the block's size, objects from 36:
// hash, size, offset of the name, name, data; each padded to an even length.
using Bytes = std::vector<uint8_t>;
using Key = std::pair<int, int>;  // type, number
constexpr int kProgram = 36, kKeymap = 37, kSample = 38, kSetup = 39, kFx = 113, kFirst = 600;
constexpr size_t kImage = 0x100000;

uint32_t get16(const Bytes& b, size_t at) { return uint32_t(b[at]) << 8 | b[at + 1]; }
void put16(Bytes& b, size_t at, int v) {
    b[at] = uint8_t(v >> 8);
    b[at + 1] = uint8_t(v);
}
size_t body(const Bytes& o) { return 4 + get16(o, 4); }

Bytes join(const Bytes& hi, const Bytes& lo) {
    Bytes v(hi.size() * 2);
    for (size_t i = 0; i < hi.size(); ++i) v[2 * i] = hi[i], v[2 * i + 1] = lo[i];
    return v;
}

std::vector<std::pair<Key, Bytes>> walk(const Bytes& d) {
    const size_t end = 32 + (0u - (get16(d, 32) << 16 | get16(d, 34)));
    std::vector<std::pair<Key, Bytes>> out;
    for (size_t p = 36; p + 6 <= end;) {
        const int h = int(get16(d, p));
        const size_t z = get16(d, p + 2);
        if (!h || !z) break;
        const Key key = h >> 10 >= 36 ? Key(h >> 10, h & 1023) : Key(h >> 8, h & 255);
        out.push_back({key, Bytes(d.begin() + std::ptrdiff_t(p), d.begin() + std::ptrdiff_t(p + z))});
        p += z + (z & 1);
    }
    return out;
}

// The new setup ROM with these objects, in place of roms.setupHi/Lo; the first 32 bytes are those of head.
void write(Roms& roms, const Bytes& head, const std::vector<std::pair<Key, Bytes>>& objects) {
    Bytes out(head.begin(), head.begin() + 32);
    out.resize(36);
    for (const auto& [key, o] : objects) {
        out.insert(out.end(), o.begin(), o.end());
        if (o.size() & 1) out.push_back(0);
    }
    const size_t end = out.size();
    put16(out, 4, int((end + 4) >> 16)), put16(out, 6, int(end + 4));
    put16(out, 32, int(uint32_t(32 - end) >> 16)), put16(out, 34, int(uint32_t(32 - end)));
    out.resize(kImage);
    for (auto* half : {&roms.setupHi, &roms.setupLo}) half->resize(kImage / 2);
    for (size_t i = 0; i < kImage / 2; ++i) roms.setupHi[i] = out[2 * i], roms.setupLo[i] = out[2 * i + 1];
}

class Merge {
public:
    Merge(const Bytes& base, const Bytes& vx) : own_(walk(base)), ours_(own_.begin(), own_.end()) {
        for (auto& [key, o] : walk(vx)) {
            if (!vx_.count(key)) order_.push_back(key);
            vx_[key] = std::move(o);
        }
    }

    std::vector<std::pair<Key, Bytes>> run() {
        for (const auto& key : order_) {
            const auto [type, n] = key;
            if (n < kFirst || (type != kProgram && type != kSetup)) continue;
            Bytes o = vx_[key];
            if (type == kSetup) {
                const size_t at = body(o) + 1;
                put16(o, at, fx(int(get16(o, at))));
            } else {
                layers(o);
            }
            add(key, std::move(o));
        }
        auto all = own_;
        all.insert(all.end(), new_.begin(), new_.end());
        std::vector<int> types;  // as they first appear
        for (const auto& [key, o] : all)
            if (std::find(types.begin(), types.end(), key.first) == types.end()) types.push_back(key.first);
        const auto place = [&](const Key& k) { return std::pair(std::find(types.begin(), types.end(), k.first) - types.begin(), k.second); };
        std::stable_sort(all.begin(), all.end(), [&](const auto& a, const auto& b) { return place(a.first) < place(b.first); });
        return all;
    }

private:
    void add(const Key& key, Bytes o) {
        taken_.insert(key);
        new_.push_back({key, std::move(o)});
    }

    // Puts a K2VX object beside the K2000's; returns its number there.
    int place(int type, int n, const Bytes& o, int limit) {
        const Key from(type, n);
        if (const auto made = moved_.find(from); made != moved_.end()) return made->second;
        const auto same = [&](int number) {
            const auto there = ours_.find({type, number});
            return there != ours_.end() && there->second.size() == o.size() && std::equal(o.begin() + 2, o.end(), there->second.begin() + 2);
        };
        int to = n;
        if (!same(n) && (ours_.count(from) || taken_.count(from))) {
            to = limit > 255 ? 200 : 128;
            while (to < limit - 1 && (ours_.count({type, to}) || vx_.count({type, to}) || taken_.count({type, to}))) ++to;
        }
        if (!same(to)) {
            Bytes copy = o;
            put16(copy, 0, type << (type < 64 ? 10 : 8) | to);
            add({type, to}, std::move(copy));
        }
        return moved_[from] = to;
    }

    int sample(int n) {
        const auto it = vx_.find({kSample, n});
        return it == vx_.end() ? n : place(kSample, n, it->second, 1024);
    }

    int fx(int n) {
        const auto it = vx_.find({kFx, n});
        return it == vx_.end() ? n : place(kFx, n, it->second, 256);
    }

    int keymap(int n) {
        const auto it = vx_.find({kKeymap, n});
        if (it == vx_.end()) return n;
        if (const auto made = moved_.find({kKeymap, n}); made != moved_.end()) return made->second;
        Bytes o = it->second;
        const size_t d = body(o);
        const int method = int(get16(o, d + 2)), entries = int(get16(o, d + 8));
        const size_t size = get16(o, d + 10);
        if (!(method & 2)) {
            put16(o, d, sample(int(get16(o, d))));
        } else {  // a sample number in each entry
            const size_t at = size_t((method & 16 ? 2 : method & 8 ? 1 : 0) + (method & 4 ? 1 : 0));
            std::set<size_t> tables;
            for (size_t i = 0; i < 8; ++i) tables.insert(12 + 2 * i + get16(o, d + 12 + 2 * i));
            for (size_t table : tables)
                for (int e = 0; e <= entries; ++e) {
                    const size_t p = d + table + size_t(e) * size + at;
                    if (const int s = int(get16(o, p))) put16(o, p, sample(s));
                }
        }
        return place(kKeymap, n, o, 1024);
    }

    void layers(Bytes& o) {
        for (size_t a = body(o); a + 1 < o.size() && o[a];) {
            const int tag = o[a];
            if (tag == 0x0F) put16(o, a + 1, fx(int(get16(o, a + 1))));
            if (tag == 0x40)
                for (size_t at : {a + 12, a + 8})  // the layer's two keymaps
                    if (const int k = int(get16(o, at))) put16(o, at, keymap(k));
            const int group = tag & 0x78;
            a += tag == 0x0F ? 8 : group == 0x08 || group == 0x20 || group == 0x50 ? 16 : group == 0x18 ? 4 : group == 0x40 ? 32 : 8;
        }
    }

    std::vector<std::pair<Key, Bytes>> own_, new_;
    std::map<Key, Bytes> ours_, vx_;
    std::vector<Key> order_;
    std::set<Key> taken_;  // by new_
    std::map<Key, int> moved_;
};
}  // namespace

void addExpansionPrograms(Roms& roms, const std::vector<uint8_t>& vxHi, const std::vector<uint8_t>& vxLo) {
    const Bytes base = join(roms.setupHi, roms.setupLo);
    write(roms, base, Merge(base, join(vxHi, vxLo)).run());
}

}  // namespace k2::app
