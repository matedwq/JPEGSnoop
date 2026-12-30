#include "av1_inter.hpp"
#include "av1_obu.hpp"
#include <algorithm>
#include <bit>
#include <type_traits>
namespace cpv {
namespace {
using Bytes = std::span<const std::uint8_t>;
void require(bool ok, const char *message) {
    if (!ok)
        throw Av1FrameUnsupported(message);
}
struct Bits {
    Bytes b;
    size_t offset{};
    unsigned read(unsigned n = 1) {
        require(n <= 32 && offset + n <= b.size() * 8, "AV1 truncated prediction header");
        unsigned x = 0;
        while (n--) {
            x = 2 * x + ((b[offset / 8] >> (7 - offset % 8)) & 1);
            ++offset;
        }
        return x;
    }
};
// AV1 sections 7.20 and 9.3. Only probability arrays are saved. The
// adaptation count after each terminal 32768 is reset for a new frame.
template <class Bank> void reset_counts(Bank &bank) {
    static_assert(std::is_trivially_copyable_v<Bank> && sizeof(Bank) % 2 == 0);
    auto words = std::bit_cast<std::array<std::uint16_t, sizeof(Bank) / 2>>(bank);
    for (size_t i = 1; i < words.size(); ++i)
        if (words[i - 1] == 32768)
            words[i] = 0;
    bank = std::bit_cast<Bank>(words);
}
struct PredictionCdfs {
    std::uint16_t type[22][3] = {{16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {23431, 32768, 0},
                                 {13171, 32768, 0}, {11470, 32768, 0}, {9770, 32768, 0},  {9100, 32768, 0},
                                 {8233, 32768, 0},  {6172, 32768, 0},  {16384, 32768, 0}, {16384, 32768, 0},
                                 {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0},
                                 {16384, 32768, 0}, {16384, 32768, 0}, {11820, 32768, 0}, {7701, 32768, 0},
                                 {16384, 32768, 0}, {16384, 32768, 0}};
    std::uint16_t uni[3][3][3] = {{{5284, 32768, 0}, {3865, 32768, 0}, {3128, 32768, 0}},
                                  {{23152, 32768, 0}, {14173, 32768, 0}, {15270, 32768, 0}},
                                  {{31774, 32768, 0}, {25120, 32768, 0}, {26710, 32768, 0}}};
    std::uint16_t joint[6][3] = {{18244, 32768, 0}, {12865, 32768, 0}, {7053, 32768, 0},
                                 {13259, 32768, 0}, {9334, 32768, 0},  {4644, 32768, 0}};
    std::uint16_t mask[6][3] = {{26607, 32768, 0}, {22891, 32768, 0}, {18840, 32768, 0},
                                {24594, 32768, 0}, {19934, 32768, 0}, {22674, 32768, 0}};
    std::uint16_t compound[8][9] = {{7760, 13823, 15808, 17641, 19156, 20666, 26891, 32768, 0},
                                    {10730, 19452, 21145, 22749, 24039, 25131, 28724, 32768, 0},
                                    {10664, 20221, 21588, 22906, 24295, 25387, 28436, 32768, 0},
                                    {13298, 16984, 20471, 24182, 25067, 25736, 26422, 32768, 0},
                                    {18904, 23325, 25242, 27432, 27898, 28258, 30758, 32768, 0},
                                    {10725, 17454, 20124, 22820, 24195, 25168, 26046, 32768, 0},
                                    {17125, 24273, 25814, 27492, 28214, 28704, 30592, 32768, 0},
                                    {13046, 23214, 24505, 25942, 27435, 28442, 29330, 32768, 0}};
    std::uint16_t kind[5][3] = {
        {1198, 32768, 0}, {2070, 32768, 0}, {9166, 32768, 0}, {7499, 32768, 0}, {22475, 32768, 0}};
    std::uint16_t back[3][2][3] = {{{2235, 32768, 0}, {1423, 32768, 0}},
                                   {{17182, 32768, 0}, {15175, 32768, 0}},
                                   {{30606, 32768, 0}, {30489, 32768, 0}}};
    std::uint16_t forward[3][3][3] = {{{4946, 32768, 0}, {9468, 32768, 0}, {1503, 32768, 0}},
                                      {{19891, 32768, 0}, {22441, 32768, 0}, {15160, 32768, 0}},
                                      {{30731, 32768, 0}, {31059, 32768, 0}, {27544, 32768, 0}}};
    std::uint16_t skip[3][3] = {{32621, 32768, 0}, {20708, 32768, 0}, {8127, 32768, 0}};
    std::uint16_t pair[5][3] = {
        {26828, 32768, 0}, {24035, 32768, 0}, {12031, 32768, 0}, {10640, 32768, 0}, {2901, 32768, 0}};
    std::uint16_t index[22][17] = {
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2438, 4440, 6599, 8663, 11005, 12874, 15751, 18094, 20359, 22362, 24127, 25702, 27752, 29450, 31171,
         32768, 0},
        {806, 3266, 6005, 6738, 7218, 7367, 7771, 14588, 16323, 17367, 18452, 19422, 22839, 26127, 29629, 32768,
         0},
        {2779, 3738, 4683, 7213, 7775, 8017, 8655, 14357, 17939, 21332, 24520, 27470, 29456, 30529, 31656, 32768,
         0},
        {1684, 3625, 5675, 7108, 9302, 11274, 14429, 17144, 19163, 20961, 22884, 24471, 26719, 28714, 30877, 32768,
         0},
        {1142, 3491, 6277, 7314, 8089, 8355, 9023, 13624, 15369, 16730, 18114, 19313, 22521, 26012, 29550, 32768,
         0},
        {2742, 4195, 5727, 8035, 8980, 9336, 10146, 14124, 17270, 20533, 23434, 25972, 27944, 29570, 31416, 32768,
         0},
        {1727, 3948, 6101, 7796, 9841, 12344, 15766, 18944, 20638, 22038, 23963, 25311, 26988, 28766, 31012, 32768,
         0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {154, 987, 1925, 2051, 2088, 2111, 2151, 23033, 23703, 24284, 24985, 25684, 27259, 28883, 30911, 32768, 0},
        {1135, 1322, 1493, 2635, 2696, 2737, 2770, 21016, 22935, 25057, 27251, 29173, 30089, 30960, 31933, 32768,
         0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0},
        {2048, 4096, 6144, 8192, 10240, 12288, 14336, 16384, 18432, 20480, 22528, 24576, 26624, 28672, 30720,
         32768, 0}};
    std::uint16_t wedge[22][3] = {{16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {20036, 32768, 0},
                                  {24957, 32768, 0}, {26704, 32768, 0}, {27530, 32768, 0}, {29564, 32768, 0},
                                  {29444, 32768, 0}, {26872, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0},
                                  {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0},
                                  {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0},
                                  {16384, 32768, 0}, {16384, 32768, 0}};
    std::uint16_t imode[3][5] = {
        {1875, 11082, 27332, 32768, 0}, {2473, 9996, 26388, 32768, 0}, {4238, 11537, 25926, 32768, 0}};
    Av1IntrabcCdf mv;
    struct Fraction {
        std::uint16_t small[2][5] = {{16384, 24576, 26624, 32768, 0}, {12288, 21248, 24128, 32768, 0}};
        std::uint16_t large[5] = {8192, 17408, 21248, 32768, 0};
        std::uint16_t small_hp[3] = {20480, 32768, 0}, large_hp[3] = {16384, 32768, 0};
    } frac[2];
    std::uint16_t drl[3][3] = {{13104, 32768, 0}, {24560, 32768, 0}, {18945, 32768, 0}};
    int difference(Av1RangeDecoder &d, unsigned axis, bool integer, bool hp) {
        auto &c = mv.component[axis];
        auto &extra = frac[axis];
        bool negative = d.symbol(c.sign);
        unsigned cls = d.symbol(c.cls);
        unsigned n = 0;
        if (!cls)
            n = d.symbol(c.class0);
        else {
            n = 1u << cls;
            for (unsigned i = 0; i < cls; ++i)
                n |= d.symbol(c.bits[i]) << i;
        }
        unsigned part = integer ? 3 : cls ? d.symbol(extra.large) : d.symbol(extra.small[n]);
        unsigned last = !hp ? 1 : cls ? d.symbol(extra.large_hp) : d.symbol(extra.small_hp);
        int magnitude = int(8 * n + 2 * part + last + 1);
        return negative ? -magnitude : magnitude;
    }
    std::uint16_t interp[16][4] = {
        {31935, 32720, 32768, 0}, {5568, 32719, 32768, 0}, {422, 2938, 32768, 0}, {28244, 32608, 32768, 0},
        {31206, 31953, 32768, 0}, {4862, 32121, 32768, 0}, {770, 1152, 32768, 0}, {20889, 25637, 32768, 0},
        {31910, 32724, 32768, 0}, {4120, 32712, 32768, 0}, {305, 2247, 32768, 0}, {27403, 32636, 32768, 0},
        {31022, 32009, 32768, 0}, {2963, 32093, 32768, 0}, {601, 943, 32768, 0},  {14969, 21398, 32768, 0}};
    std::uint16_t is_inter[4][3] = {{806, 32768, 0}, {16662, 32768, 0}, {20186, 32768, 0}, {26538, 32768, 0}};
    std::uint16_t y[4][14] = {
        {22801, 23489, 24293, 24756, 25601, 26123, 26606, 27418, 27945, 29228, 29685, 30349, 32768, 0},
        {18673, 19845, 22631, 23318, 23950, 24649, 25527, 27364, 28152, 29701, 29984, 30852, 32768, 0},
        {19770, 20979, 23396, 23939, 24241, 24654, 25136, 27073, 27830, 29360, 29730, 30659, 32768, 0},
        {20155, 21301, 22838, 23178, 23261, 23533, 23703, 24804, 25352, 26575, 27016, 28049, 32768, 0}};
    std::uint16_t single[3][6][3] = {{{4897, 32768, 0},
                                      {1555, 32768, 0},
                                      {4236, 32768, 0},
                                      {8650, 32768, 0},
                                      {904, 32768, 0},
                                      {1444, 32768, 0}},
                                     {{16973, 32768, 0},
                                      {16751, 32768, 0},
                                      {19647, 32768, 0},
                                      {24773, 32768, 0},
                                      {11014, 32768, 0},
                                      {15087, 32768, 0}},
                                     {{29744, 32768, 0},
                                      {30279, 32768, 0},
                                      {31194, 32768, 0},
                                      {31895, 32768, 0},
                                      {26875, 32768, 0},
                                      {30304, 32768, 0}}};
    std::uint16_t new_mv[6][3] = {{24035, 32768, 0}, {16630, 32768, 0}, {15339, 32768, 0},
                                  {8386, 32768, 0},  {12222, 32768, 0}, {4676, 32768, 0}};
    std::uint16_t zero[2][3] = {{2175, 32768, 0}, {1054, 32768, 0}};
    std::uint16_t ref_mv[6][3] = {{23974, 32768, 0}, {24188, 32768, 0}, {17848, 32768, 0},
                                  {28622, 32768, 0}, {24312, 32768, 0}, {19923, 32768, 0}};
    std::uint16_t blend[3][3] = {{26887, 32768, 0}, {27597, 32768, 0}, {30237, 32768, 0}};
    std::uint16_t obmc[22][3] = {{16384, 32768, 0}, {16384, 32768, 0}, {16384, 32768, 0}, {10437, 32768, 0},
                                 {9371, 32768, 0},  {9301, 32768, 0},  {17432, 32768, 0}, {14423, 32768, 0},
                                 {15142, 32768, 0}, {25817, 32768, 0}, {22823, 32768, 0}, {22083, 32768, 0},
                                 {30128, 32768, 0}, {31014, 32768, 0}, {31560, 32768, 0}, {32638, 32768, 0},
                                 {16384, 32768, 0}, {16384, 32768, 0}, {23664, 32768, 0}, {20901, 32768, 0},
                                 {24008, 32768, 0}, {26879, 32768, 0}};
    std::uint16_t motion[22][4] = {
        {10923, 21845, 32768, 0}, {10923, 21845, 32768, 0}, {10923, 21845, 32768, 0}, {7651, 24760, 32768, 0},
        {4738, 24765, 32768, 0},  {5391, 25528, 32768, 0},  {19419, 26810, 32768, 0}, {5123, 23606, 32768, 0},
        {11606, 24308, 32768, 0}, {26260, 29116, 32768, 0}, {20360, 28062, 32768, 0}, {21679, 26830, 32768, 0},
        {29516, 30701, 32768, 0}, {28898, 30397, 32768, 0}, {30878, 31335, 32768, 0}, {32507, 32558, 32768, 0},
        {10923, 21845, 32768, 0}, {10923, 21845, 32768, 0}, {28799, 31390, 32768, 0}, {26431, 30774, 32768, 0},
        {28973, 31594, 32768, 0}, {29742, 31203, 32768, 0}};
};
} // namespace
struct Av1SavedCdfs {
    Av1PartitionCdfs partition;
    decltype(Av1BlockState::skip_) skip{{{31671, 32768, 0}, {16515, 32768, 0}, {4576, 32768, 0}}};
    decltype(Av1BlockState::seg_) seg{};
    decltype(Av1BlockState::predicted_) predicted{};
    bool has_segments{};
    decltype(Av1BlockState::dq_) dq{28160, 32120, 32677, 32768, 0};
    decltype(Av1BlockState::dlf_) dlf = dq;
    decltype(Av1BlockState::multi_) multi{{dq, dq, dq, dq}};
    Av1IntraModeCdfs intra;
    Av1IntraToolCdfs tools;
    Av1PaletteMapCdfs maps;
    Av1IntraTxCdfs tx;
    Av1VarTxCdf var;
    Av1ResidualCdfs residual;
    PredictionCdfs pred;
    Av1RestorationState restore;
    explicit Av1SavedCdfs(unsigned q) : residual(q) {}
    void transfer(Av1TileResidualReader &tile, bool load) {
        auto &p = tile.prefix_;
        auto copy = [load](auto &live, auto &saved) {
            if (load)
                live = saved;
            else {
                saved = live;
                reset_counts(saved);
            }
        };
        copy(p.walker_.bank_, partition);
        copy(p.blocks_.skip_, skip);
        if(!load||has_segments){
            copy(p.blocks_.seg_,seg);
            copy(p.blocks_.predicted_,predicted);
            has_segments=true;
        }
        copy(p.blocks_.dq_, dq);
        copy(p.blocks_.dlf_, dlf);
        copy(p.blocks_.multi_, multi);
        copy(p.modes_, intra);
        copy(p.tools_, tools);
        copy(p.maps_, maps);
        copy(p.tx_, tx);
        copy(p.var_tx_, var);
        copy(tile.residual_.bank_, residual);
        copy(p.restoration_.wiener_, restore.wiener_);
        copy(p.restoration_.sgr_, restore.sgr_);
        copy(p.restoration_.switchable_, restore.switchable_);
        if (!load)
            reset_counts(pred);
    }
    void attach(Av1TileResidualReader &tile, Av1VideoFrame *video) { tile.prefix_.video_ = video; }
};
void Av1VideoFrame::prepare(const Av1TileLayout &layout, const Av1Quantization &q,
                            const Av1FilterHeader &filter_header) {
    context_tile=layout.context_id;
    quant=q;loop=filter_header;
    if(q.segmentation){
        segments.resize(size_t(geometry.mi_rows)*geometry.mi_cols);
    }
    compound = filter_header.compound;
    skip_mode = filter_header.skip_mode;
    if (primary != 7)
        entropy = std::make_shared<Av1SavedCdfs>(*refs[primary]->entropy);
    else
        entropy = std::make_shared<Av1SavedCdfs>(q.base_q);
    if(layout.cols_log2||layout.rows_log2)initial=entropy;
    warped_motion = filter_header.warped_motion;
    if (inter)
        neighbors.resize(size_t(geometry.mi_rows) * geometry.mi_cols);
    motion.resize(neighbors.size());
    if (inter && filter == 4)
        filters.resize(neighbors.size());
}
void Av1VideoFrame::begin(Av1TileResidualReader &reader,const Av1TileExtent &extent) {
    tile=extent;
    if(initial)entropy=std::make_shared<Av1SavedCdfs>(*initial);
    if (inter)
        entropy->attach(reader, this);
    if (primary != 7)
        entropy->transfer(reader, true);
}
void Av1VideoFrame::finish(Av1TileResidualReader &reader) {
    if (!geometry.disable_end_cdf)
        entropy->transfer(reader, false);
    else if (primary != 7)
        entropy = refs[primary]->entropy;
    else
        entropy->pred = PredictionCdfs{};
    // Each tile starts with the same frame context. Only context_update_tile_id
    // contributes the entropy state carried into the next picture.
    if(tile.id==context_tile)saved=entropy;
}
bool Av1VideoFrame::read_skip(Av1RangeDecoder &d, const Av1PartitionLeaf &g) {
    if (!skip_mode || g.width < 2 || g.height < 2)
        return false;
    auto stride = geometry.mi_cols;
    size_t idx = size_t(g.row) * stride + g.col;
    auto ctx = (g.row>tile.mi_y0 && motion[idx - stride].skip) + (g.col>tile.mi_x0 && motion[idx - 1].skip);
    return d.symbol(entropy->pred.skip[ctx]);
}
namespace {
int distance(unsigned a, unsigned b, unsigned bits) {
    if (!bits)
        return 0;
    int m = 1 << bits;
    return int((a - b + m / 2) & (m - 1)) - m / 2;
}
Av1Displacement project(Av1MotionSample sample, int num) {
    auto component = [&](int v) {
        int weight = std::clamp(num, -31, 31) * (16384 / sample.denominator);
        int p = weight * v;
        return std::clamp((p < 0 ? -1 : 1) * ((std::abs(p) + 8192) >> 14), -16383, 16383);
    };
    return {component(sample.mv.row), component(sample.mv.col)};
}
} // namespace
void Av1VideoFrame::save_field(Av1Picture &pic, unsigned bits) const {
    const auto &f = geometry;
    pic.field.resize(size_t(f.mi_rows / 2) * (f.mi_cols / 2));
    for (unsigned y = 1; y < f.mi_rows; y += 2)
        for (unsigned x = 1; x < f.mi_cols; x += 2) {
            auto i = size_t(y) * f.mi_cols + x;
            auto save = [&](unsigned ref, Av1Displacement mv) {
                if (!ref || std::abs(mv.row) > 4095 || std::abs(mv.col) > 4095)
                    return;
                int delta = -distance(pic.hints[ref - 1], f.order_hint, bits);
                // AV1 7.19 stores the last eligible past-facing vector, even
                // when it is too distant for projection (7.9.2). Clipping here
                // would incorrectly restore the first vector of a compound.
                if (delta > 0)
                    pic.field[size_t(y / 2) * (f.mi_cols / 2) + x / 2] = {mv, delta};
            };
            save(neighbors[i], motion[i].mv);
            save(motion[i].second, motion[i].mv2);
        }
}
void Av1VideoFrame::project_field(unsigned bits) {
    const auto &f = geometry;
    const int rows = int(f.mi_rows / 2), cols = int(f.mi_cols / 2);
    projected.resize(size_t(rows) * cols);
    auto convert = [&](unsigned i, int sign) {
        auto &r = *refs[i];
        int delta = distance(r.raster.frame.order_hint, f.order_hint, bits);
        if (r.field.empty() || r.raster.frame.mi_cols != f.mi_cols || r.raster.frame.mi_rows != f.mi_rows)
            return 0;
        if (std::abs(delta) > 31)
            return 1;
        for (int y = 0; y < rows; ++y)
            for (int x = 0; x < cols; ++x) {
                auto sample = r.field[size_t(y) * cols + x];
                if (!sample.denominator || sample.denominator > 31)
                    continue;
                auto offset = project(sample, delta * sign);
                int row = y + sign * (offset.row / 64), col = x + sign * (offset.col / 64);
                if (row < 0 || row >= rows || col < 0 || col >= cols || row / 8 != y / 8 ||
                    std::abs(col / 8 - x / 8) > 1)
                    continue;
                projected[size_t(row) * cols + col] = sample;
            }
        return 1;
    };
    if (refs[0]->hints[6] != refs[3]->raster.frame.order_hint)
        convert(0, -1);
    int remaining = 1;
    for (unsigned i = 4; i <= 6 && remaining >= 0; ++i)
        if (distance(refs[i]->raster.frame.order_hint, f.order_hint, bits) > 0)
            remaining -= convert(i, 1);
    if (remaining >= 0)
        convert(1, -1);
}
void Av1VideoFrame::modes(Av1RangeDecoder &d, Av1LeafPrefix &p, Av1IntraModeCdfs &intra, const Av1Sequence &s,
                          const Av1FramePrefix &f, int above, int left) {
    const auto &g = p.geometry;
    const auto y = g.row, x = g.col, w = g.width, h = g.height;
    const bool hasTop=y>tile.mi_y0,hasLeft=x>tile.mi_x0;
    auto at = [&](int r, int c) -> unsigned {
        if (!inside(r,c))
            return 0;
        return neighbors[size_t(r) * f.mi_cols + c];
    };
    unsigned u = at(int(y) - 1, x), v = at(y, int(x) - 1);
    unsigned ctx = hasTop && hasLeft ? (!u && !v ? 3 : unsigned(!u || !v)) : (!hasLeft && !hasTop ? 0 : 2 * unsigned(!u && !v));
    auto &bank = entropy->pred;
    const unsigned group = std::min(3u, unsigned(std::countr_zero(std::min(w, h))));
    unsigned base = p.block.segment * 8;
    bool fixedRef = quant.segmentation && quant.feature_enabled[base + 5];
    bool fixedGlobal = quant.segmentation && (quant.feature_enabled[base + 6] || quant.feature_enabled[base + 7]);
    bool forced = fixedRef || fixedGlobal;
    const bool is_inter =
        fixedRef ? quant.feature_data[base + 5] != 0 : fixedGlobal || p.skip_mode || d.symbol(bank.is_inter[ctx]);
    Motion cell{{}, static_cast<unsigned char>(w), static_cast<unsigned char>(h), false};
    auto save = [&]() {
        for (unsigned j = 0; j < g.visible_height; ++j)
            std::fill_n(motion.begin() + size_t(y + j) * f.mi_cols + x, g.visible_width, cell);
    };
    if (!is_inter) {
        save();
        p.modes = read_av1_intra_modes(d, intra, s, f, p.block, y, x, above, left, bank.y[group]);
        return;
    }
    const auto pos = size_t(y) * f.mi_cols + x;
    unsigned u2 = hasTop ? motion[pos - f.mi_cols].second : 0, v2 = hasLeft ? motion[pos - 1].second : 0;
    unsigned pair_ctx = 1;
    if (hasLeft && hasTop) {
        if (!u2 && !v2)
            pair_ctx = (u >= 5) ^ (v >= 5);
        else if (u2 && v2)
            pair_ctx = 4;
        else
            pair_ctx = 2 + (u2 ? (!v || v >= 5) : (!u || u >= 5));
    } else if (hasLeft || hasTop)
        pair_ctx = (u2 || v2) ? 3 : (u >= 5 || v >= 5);
    const bool pair = p.skip_mode || (!forced && compound && group && d.symbol(bank.pair[pair_ctx]));
    auto branch = [&](unsigned i, unsigned lo, unsigned split, unsigned hi) {
        auto count = [&](unsigned ref) { return ref < lo || ref > hi ? 0 : ref < split ? 1 : -1; };
        int delta = count(u) + count(v) + count(u2) + count(v2);
        unsigned index = 1 + (delta > 0) - (delta < 0);
        if (i >= 6)
            return d.symbol(bank.uni[index][i - 6]);
        if (pair) {
            if (i == 1 || i == 5)
                return d.symbol(bank.back[index][i == 5]);
            return d.symbol(bank.forward[index][i - 2]);
        }
        return d.symbol(bank.single[1 + (delta > 0) - (delta < 0)][i]);
    };
    unsigned ref;
    if (p.skip_mode) {
        ref = skip_pair[0];
        cell.second = static_cast<unsigned char>(skip_pair[1]);
        cell.skip = true;
    } else if(forced){
        ref=fixedRef?unsigned(quant.feature_data[base+5]):1;
        require(ref>=1&&ref<=7,"AV1 segment reference");
    } else if (pair) {
        unsigned kind = 2;
        const bool up = u2 && ((u >= 5) == (u2 >= 5)), leftPair = v2 && ((v >= 5) == (v2 >= 5));
        const bool same = (u >= 5) == (v >= 5);
        if (u && v) {
            if (!u2 && !v2)
                kind = 1 + 2 * same;
            else if (!u2 || !v2)
                kind = up || leftPair ? 3 + same : 1;
            else if (up && leftPair)
                kind = 3 + same;
            else
                kind = 2 * (up || leftPair);
        } else if (u2 || v2)
            kind = hasLeft && hasTop ? 1 + 2 * (up || leftPair) : 4 * (up || leftPair);
        if (d.symbol(bank.kind[kind])) {
            ref = branch(2, 1, 3, 4) ? 3 + branch(4, 3, 4, 4) : 1 + branch(3, 1, 2, 2);
            cell.second = static_cast<unsigned char>(branch(1, 5, 7, 7) ? 7 : 5 + branch(5, 5, 6, 6));
        } else if (branch(6, 1, 5, 7)) {
            ref = 5;
            cell.second = 7;
        } else {
            ref = 1;
            cell.second = static_cast<unsigned char>(branch(7, 2, 3, 4) ? 3 + branch(8, 3, 4, 4) : 2);
        }
    } else if (branch(0, 1, 5, 7))
        ref = branch(1, 5, 7, 7) ? 7 : 5 + branch(5, 5, 6, 6);
    else
        ref = branch(2, 1, 3, 4) ? 3 + branch(4, 3, 4, 4) : 1 + branch(3, 1, 2, 2);
    if (pair)
        p.second = &refs[cell.second - 1]->raster;
    p.ref_id = ref;
    p.reference = &refs[ref - 1]->raster;
    p.modes.has_chroma = !s.mono && !(s.sy && h == 1 && !(y & 1)) && !(s.sx && w == 1 && !(x & 1));
    p.modes.y_mode = p.modes.uv_mode = 0;
    if (p.modes.has_chroma && (w == 1 || h == 1))
        p.overlap = this;
    auto global_vector=[&](unsigned id){
        const auto& model=loop.global[id-1];
        const auto& m=model.params;
        const int cx=int(x*4+w*2)-1,cy=int(y*4+h*2)-1;
        auto component=[&](int a,int b,int offset){
            const auto v=std::int64_t(a)*cx+std::int64_t(b)*cy+offset;
            const unsigned shift=high_precision?13:14;
            auto mag=int((std::abs(v)+(1<<(shift-1)))>>shift)*(high_precision?1:2);
            if(integer)mag=(mag+3)/8*8;
            return (v<0?-1:1)*std::min(mag,16383);
        };
        return Av1Displacement{component(m[4],m[5]-65536,m[1]),component(m[2]-65536,m[3],m[0])};
    };
    auto gm=global_vector(ref),gm2=pair?global_vector(cell.second):Av1Displacement{};
    struct Entry {
        Av1Displacement mv;
        unsigned weight{};
        Av1Displacement mv2;
    };
    struct Stack {
        std::array<Entry, 8> entries{};
        unsigned count{}, nearest{};
    } stack;
    bool top = false, side = false, overlap = false, found_new = false;
    auto insert = [&](Av1Displacement mv, Av1Displacement other, unsigned weight) {
        for (unsigned i = 0; i < stack.count; ++i) {
            auto &entry = stack.entries[i];
            if (entry.mv.row == mv.row && entry.mv.col == mv.col && entry.mv2.row == other.row &&
                entry.mv2.col == other.col) {
                entry.weight += weight;
                return;
            }
        }
        if (stack.count < stack.entries.size())
            stack.entries[stack.count++] = {mv, weight, other};
    };
    auto add = [&](int row, int col, unsigned weight, bool &match) {
        if (!at(row, col))
            return;
        const auto &n = motion[size_t(row) * f.mi_cols + col];
        if (pair && (at(row, col) != ref || n.second != cell.second))
            return;
        if (!pair && at(row, col) != ref && n.second != ref)
            return;
        auto mv = at(row, col) == ref ? n.mv : n.mv2;
        auto other = pair ? n.mv2 : Av1Displacement{};
        // A spatial GLOBALMV candidate refers to the current block center,
        // not the center at which the neighboring block was predicted.
        if (n.global && (pair || std::min(n.width, n.height) >= 2)) {
            if (loop.global[ref - 1].type > 1) mv = gm;
            if (pair && loop.global[cell.second - 1].type > 1) other = gm2;
        }
        found_new |= n.explicit_mv;
        match = true;
        insert(mv, other, weight);
    };
    auto scan = [&](bool row, int delta, bool &match) {
        int offset = 0;
        if (delta < -1) {
            delta += int((row ? y : x) & 1);
            offset = 1 - int((row ? x : y) & 1);
        }
        const unsigned length = row ? w : h;
        for (unsigned i = 0; i < std::min(16u, length);) {
            const int r = int(y) + (row ? delta : offset + int(i));
            const int c = int(x) + (row ? offset + int(i) : delta);
            if (!inside(r,c))
                break;
            const auto &n = motion[size_t(r) * f.mi_cols + c];
            unsigned step = std::min<unsigned>(length, row ? n.width : n.height);
            step = std::max(step, length >= 16 ? 4u : delta < -1 ? 2u : 1u);
            add(r, c, 2 * step, match);
            i += step;
        }
    };
    for (unsigned i = 1; i < g.visible_width; i += 2)
        overlap |= at(int(y) - 1, x + i) != 0;
    for (unsigned i = 1; i < g.visible_height; i += 2)
        overlap |= at(y + i, int(x) - 1) != 0;
    scan(true, -1, top);
    scan(false, -1, side);
    if (std::max(w, h) <= 16)
        add(int(y) - 1, x + w, 4, top);
    const unsigned close = top + side;
    const bool adjacent_new = found_new;
    stack.nearest = stack.count;
    for (unsigned i = 0; i < stack.nearest; ++i)
        stack.entries[i].weight += 640;
    bool candidate = false;
    if (temporal) {
        auto sample = [&](int dy, int dx) {
            int cy = (int(y) + dy) | 1, cx = (int(x) + dx) | 1;
            if (!inside(cy,cx))
                return;
            auto field = projected[size_t(cy / 2) * (f.mi_cols / 2) + cx / 2];
            if (!field.denominator)
                return;
            auto vector = [&](unsigned id) {
                auto mv = project(
                    field, distance(f.order_hint, refs[id - 1]->raster.frame.order_hint, s.order_hint_bits));
                auto precision = [&](int v) {
                    return integer          ? (v < 0 ? -1 : 1) * ((std::abs(v) + 3) / 8) * 8
                           : high_precision ? v
                                            : v / 2 * 2;
                };
                return Av1Displacement{precision(mv.row), precision(mv.col)};
            };
            auto a = vector(ref), b = pair ? vector(cell.second) : Av1Displacement{};
            if (!dy && !dx)
                candidate = std::max({std::abs(a.row-gm.row), std::abs(a.col-gm.col), std::abs(b.row-gm2.row), std::abs(b.col-gm2.col)}) < 16;
            insert(a, b, 2);
        };
        for (unsigned j = 0; j < std::min(16u, h); j += h >= 16 ? 4 : 2)
            for (unsigned i = 0; i < std::min(16u, w); i += w >= 16 ? 4 : 2)
                sample(j, i);
        if (w >= 2 && h >= 2 && w < 16 && h < 16) {
            auto extra = [&](int j, int i) {
                if (unsigned(int(y % 16) + j) < 16 && unsigned(int(x % 16) + i) < 16)
                    sample(j, i);
            };
            extra(h, -2);
            extra(h, w);
            extra(h - 2, w);
        }
    }
    add(int(y) - 1, int(x) - 1, 4, top);
    scan(true, -3, top);
    scan(false, -3, side);
    if (h > 1)
        scan(true, -5, top);
    if (w > 1)
        scan(false, -5, side);
    auto sort = [&](unsigned a, unsigned b) {
        std::stable_sort(stack.entries.begin() + a, stack.entries.begin() + b,
                         [](auto &left, auto &right) { return left.weight > right.weight; });
    };
    sort(0, stack.nearest);
    sort(stack.nearest, stack.count);
    // Complete a short stack using partial matches and motion from
    // neighboring references on the same or opposite side of this frame.
    if (stack.count < 2) {
        struct Choices {
            Av1Displacement same[2]{}, other[2]{};
            unsigned exact{}, different{};
            Av1Displacement pick(unsigned i) const { return i < exact ? same[i] : other[i - exact]; }
        } list[2]{};
        for(auto& mv:list[0].other)mv=gm;
        for(auto& mv:list[1].other)mv=gm2;
        auto future = [&](unsigned id) {
            return distance(refs[id - 1]->raster.frame.order_hint, f.order_hint, s.order_hint_bits) > 0;
        };
        auto collect = [&](unsigned id, Av1Displacement mv) {
            if (!id)
                return;
            auto adjust = [&](unsigned target) {
                return future(id) == future(target) ? mv : Av1Displacement{-mv.row, -mv.col};
            };
            if (!pair) {
                insert(adjust(ref), {}, 2);
                return;
            }
            for (unsigned k = 0; k < 2; ++k) {
                unsigned target = k ? cell.second : ref;
                auto &l = list[k];
                if (id == target && l.exact < 2)
                    l.same[l.exact++] = mv;
                else if (l.different < 2)
                    l.other[l.different++] = adjust(target);
            }
        };
        for (unsigned pass = 0; pass < 2; ++pass) {
            if (pass ? !hasLeft : !hasTop)
                continue;
            for (unsigned i = 0; i < std::min({16u, g.visible_width, g.visible_height}) && stack.count < 2;) {
                size_t idx = pass ? pos + size_t(i) * f.mi_cols - 1 : pos - f.mi_cols + i;
                auto &m = motion[idx];
                collect(neighbors[idx], m.mv);
                collect(m.second, m.mv2);
                unsigned step = pass ? m.height : m.width;
                if (!step)
                    break;
                i += step;
            }
        }
        if (pair) {
            auto eq = [](Av1Displacement a, Av1Displacement b) { return a.row == b.row && a.col == b.col; };
            auto &e = stack.entries[0];
            unsigned start = stack.count && eq(list[0].pick(0), e.mv) && eq(list[1].pick(0), e.mv2);
            for (unsigned i = start; stack.count < 2; ++i)
                stack.entries[stack.count++] = {list[0].pick(i), 2, list[1].pick(i)};
        }
    }
    for (unsigned i = 0; i < stack.count; ++i) {
        auto clamp = [&](Av1Displacement &mv) {
            mv.row = std::clamp(mv.row, -128 - int(y + h) * 32, 128 + int(f.mi_rows - y) * 32);
            mv.col = std::clamp(mv.col, -128 - int(x + w) * 32, 128 + int(f.mi_cols - x) * 32);
        };
        clamp(stack.entries[i].mv);
        if (pair)
            clamp(stack.entries[i].mv2);
    }
    for(unsigned i=stack.count;i<2;++i)stack.entries[i].mv=gm;
    unsigned total = top + side;
    unsigned nc = close == 2 ? 5 - adjacent_new : close == 1 ? 3 - adjacent_new : std::min(total, 1u);
    unsigned rc = close == 2 ? 5 : close == 1 ? 2 + total : total;
    constexpr unsigned map[][5] = {{0, 1, 1, 1, 1}, {1, 2, 3, 4, 4}, {4, 4, 5, 6, 7}};
    unsigned mode = pair && !p.skip_mode ? d.symbol(bank.compound[map[rc / 2][std::min(nc, 4u)]]) : 0;
    bool first_new = pair ? (mode == 3 || mode == 5 || mode == 7) : !fixedGlobal && !d.symbol(bank.new_mv[nc]);
    bool second_new = pair && (mode == 2 || mode == 4 || mode == 7);
    cell.explicit_mv = first_new || second_new;
    const bool global = pair ? mode == 6 : fixedGlobal || (!cell.explicit_mv && !d.symbol(bank.zero[temporal && !candidate]));
    p.global_mv = cell.global = global;
    bool globalWarp=global&&group&&!integer&&
        (loop.global[ref-1].type>1||(pair&&loop.global[cell.second-1].type>1));
    if(global){
        p.displacement=cell.mv=gm;
        p.mv2=cell.mv2=gm2;
        auto set=[&](unsigned id,Av1LeafPrefix::Warp& warp){
            const auto& model=loop.global[id-1];
            if(!globalWarp||model.type<=1)return;
            const auto& t=model.params;
            warp={t[0],t[1],t[2],t[3],t[4],t[5]};
            av1_validate_warp(warp);
            warp.selected=true;
        };
        set(ref,p.warp);
        if(pair)set(cell.second,p.warp2);
    }else{
        const bool near_mode =
            pair ? (mode == 1 || mode == 4 || mode == 5) : !cell.explicit_mv && d.symbol(bank.ref_mv[rc]);
        unsigned index = near_mode;
        if ((pair ? mode == 7 : cell.explicit_mv) || near_mode) {
            for (unsigned end = index + 2; index < end && index + 1 < stack.count; ++index) {
                unsigned context = index >= stack.nearest ? 2 : index + 1 == stack.nearest ? 1 : 0;
                if (!d.symbol(bank.drl[context]))
                    break;
            }
        }
        auto assign = [&](Av1Displacement mv, bool fresh) {
            if (fresh) {
                auto joint = d.symbol(bank.mv.joint);
                if (joint & 2)
                    mv.row += bank.difference(d, 0, integer, high_precision);
                if (joint & 1)
                    mv.col += bank.difference(d, 1, integer, high_precision);
            }
            require(std::abs(mv.row) < 16384 && std::abs(mv.col) < 16384, "AV1 vector range");
            return mv;
        };
        p.displacement = cell.mv = assign(stack.entries[index].mv, first_new);
        if (pair)
            p.mv2 = cell.mv2 = assign(stack.entries[index].mv2, second_new);
    }
    const unsigned level = std::countr_zero(std::min(w, h));
    unsigned sz = 3 * level;
    if (std::max(w, h) == 4 * std::min(w, h))
        sz = 16 + 2 * group + (w > h);
    else if (w != h)
        sz = 3 * level + 1 + (w > h);
    else if (w > 8)
        sz = 3 * unsigned(std::countr_zero(w));
    require(sz < 22, "AV1 block size");
    if (!pair && s.interintra && sz >= 3 && sz <= 9 && d.symbol(bank.blend[group - 1])) {
        p.blend_mode = int(d.symbol(bank.imode[group - 1]));
        if (d.symbol(bank.wedge[sz]))
            p.wedge = int(d.symbol(bank.index[sz]));
        cell.blended = true;
        overlap = false;
    }
    if (!pair && motion_switch && group && overlap && !globalWarp) {
        const bool warped =
            !integer && warped_motion && p.reference->frame.width == f.width && av1_warp_samples(*this, p);
        const auto mode = warped ? d.symbol(bank.motion[sz]) : d.symbol(bank.obmc[sz]);
        p.warp.selected = mode == 2;
        if (mode == 1)
            p.overlap = this;
    }
    if (pair && !p.skip_mode) {
        auto neighbor = [&](unsigned first, unsigned second, size_t index, bool mask) {
            if (!second)
                return first == 7 ? (mask ? 3u : 1u) : 0u;
            return unsigned(mask ? motion[index].masked : !motion[index].weighted);
        };
        auto context = [&](bool mask) {
            return neighbor(u, u2, pos - f.mi_cols, mask) + neighbor(v, v2, pos - 1, mask);
        };
        cell.masked = s.masked_compound && d.symbol(bank.mask[std::min(5u, context(true))]);
        if (cell.masked) {
            bool hasWedge = (sz >= 3 && sz <= 9) || sz == 18 || sz == 19;
            if (hasWedge && !d.symbol(bank.type[sz]))
                p.pair_wedge = int(d.symbol(bank.index[sz]));
            else
                p.difference_mask = true;
            p.invert_mask = d.boolean();
        } else if (s.jnt_comp) {
            auto dist = [&](unsigned id) {
                return std::abs(distance(refs[id - 1]->raster.frame.order_hint, f.order_hint, s.order_hint_bits));
            };
            int a = dist(ref), b = dist(cell.second);
            cell.weighted = !d.symbol(bank.joint[3 * (a == b) + context(false)]);
            if (cell.weighted) {
                int nearDistance = std::min({31, a, b}), farDistance = std::min(31, std::max(a, b));
                int weight = !nearDistance                        ? 13
                             : nearDistance * 3 > farDistance * 2 ? 9
                             : nearDistance * 5 > farDistance * 2 ? 11
                             : nearDistance * 7 > farDistance * 2 ? 12
                                                                  : 13;
                p.pair_weight = 4 * (b <= a ? 16 - weight : weight);
            }
        }
    }
    save();
    if (filter == 4) {
        // AV1 5.11.23. An identity global model also omits the selector.
        const bool translated = loop.global[ref - 1].type == 1 ||
                                (pair && loop.global[cell.second - 1].type == 1);
        if (!p.skip_mode && (!p.warp.selected || global) && (!global || !group || translated)) {
            const size_t origin = size_t(y) * f.mi_cols + x;
            for (unsigned dir = 0; dir <= s.dual_filter; ++dir) {
                unsigned a = (u == ref || u2 == ref) ? filters[origin - f.mi_cols][dir] : 3;
                unsigned b = (v == ref || v2 == ref) ? filters[origin - 1][dir] : 3;
                unsigned idx = dir * 8 + 4 * pair + (a == b || b == 3 ? a : a == 3 ? b : 3);
                p.interpolation[dir] = static_cast<unsigned char>(d.symbol(bank.interp[idx]));
            }
            if (!s.dual_filter)
                p.interpolation[1] = p.interpolation[0];
        }
        for (unsigned i = 0; i < g.visible_height; ++i)
            std::fill_n(filters.begin() + size_t(y + i) * f.mi_cols + x, g.visible_width, p.interpolation);
    } else
        p.interpolation.fill(static_cast<unsigned char>(filter));
    for (unsigned i = 0; i < g.visible_height; ++i)
        std::fill_n(neighbors.begin() + size_t(y + i) * f.mi_cols + x, g.visible_width,
                    static_cast<unsigned char>(ref));
}
namespace {
// AV1 section 7.11.3.4, normative interpolation coefficients.
constexpr int subpel[6][16][8] = {{{0, 0, 0, 128, 0, 0, 0, 0},
                                   {0, 2, -6, 126, 8, -2, 0, 0},
                                   {0, 2, -10, 122, 18, -4, 0, 0},
                                   {0, 2, -12, 116, 28, -8, 2, 0},
                                   {0, 2, -14, 110, 38, -10, 2, 0},
                                   {0, 2, -14, 102, 48, -12, 2, 0},
                                   {0, 2, -16, 94, 58, -12, 2, 0},
                                   {0, 2, -14, 84, 66, -12, 2, 0},
                                   {0, 2, -14, 76, 76, -14, 2, 0},
                                   {0, 2, -12, 66, 84, -14, 2, 0},
                                   {0, 2, -12, 58, 94, -16, 2, 0},
                                   {0, 2, -12, 48, 102, -14, 2, 0},
                                   {0, 2, -10, 38, 110, -14, 2, 0},
                                   {0, 2, -8, 28, 116, -12, 2, 0},
                                   {0, 0, -4, 18, 122, -10, 2, 0},
                                   {0, 0, -2, 8, 126, -6, 2, 0}},
                                  {{0, 0, 0, 128, 0, 0, 0, 0},
                                   {0, 2, 28, 62, 34, 2, 0, 0},
                                   {0, 0, 26, 62, 36, 4, 0, 0},
                                   {0, 0, 22, 62, 40, 4, 0, 0},
                                   {0, 0, 20, 60, 42, 6, 0, 0},
                                   {0, 0, 18, 58, 44, 8, 0, 0},
                                   {0, 0, 16, 56, 46, 10, 0, 0},
                                   {0, -2, 16, 54, 48, 12, 0, 0},
                                   {0, -2, 14, 52, 52, 14, -2, 0},
                                   {0, 0, 12, 48, 54, 16, -2, 0},
                                   {0, 0, 10, 46, 56, 16, 0, 0},
                                   {0, 0, 8, 44, 58, 18, 0, 0},
                                   {0, 0, 6, 42, 60, 20, 0, 0},
                                   {0, 0, 4, 40, 62, 22, 0, 0},
                                   {0, 0, 4, 36, 62, 26, 0, 0},
                                   {0, 0, 2, 34, 62, 28, 2, 0}},
                                  {{0, 0, 0, 128, 0, 0, 0, 0},
                                   {-2, 2, -6, 126, 8, -2, 2, 0},
                                   {-2, 6, -12, 124, 16, -6, 4, -2},
                                   {-2, 8, -18, 120, 26, -10, 6, -2},
                                   {-4, 10, -22, 116, 38, -14, 6, -2},
                                   {-4, 10, -22, 108, 48, -18, 8, -2},
                                   {-4, 10, -24, 100, 60, -20, 8, -2},
                                   {-4, 10, -24, 90, 70, -22, 10, -2},
                                   {-4, 12, -24, 80, 80, -24, 12, -4},
                                   {-2, 10, -22, 70, 90, -24, 10, -4},
                                   {-2, 8, -20, 60, 100, -24, 10, -4},
                                   {-2, 8, -18, 48, 108, -22, 10, -4},
                                   {-2, 6, -14, 38, 116, -22, 10, -4},
                                   {-2, 6, -10, 26, 120, -18, 8, -2},
                                   {-2, 4, -6, 16, 124, -12, 6, -2},
                                   {0, 2, -2, 8, 126, -6, 2, -2}},
                                  {{0, 0, 0, 128, 0, 0, 0, 0},
                                   {0, 0, 0, 120, 8, 0, 0, 0},
                                   {0, 0, 0, 112, 16, 0, 0, 0},
                                   {0, 0, 0, 104, 24, 0, 0, 0},
                                   {0, 0, 0, 96, 32, 0, 0, 0},
                                   {0, 0, 0, 88, 40, 0, 0, 0},
                                   {0, 0, 0, 80, 48, 0, 0, 0},
                                   {0, 0, 0, 72, 56, 0, 0, 0},
                                   {0, 0, 0, 64, 64, 0, 0, 0},
                                   {0, 0, 0, 56, 72, 0, 0, 0},
                                   {0, 0, 0, 48, 80, 0, 0, 0},
                                   {0, 0, 0, 40, 88, 0, 0, 0},
                                   {0, 0, 0, 32, 96, 0, 0, 0},
                                   {0, 0, 0, 24, 104, 0, 0, 0},
                                   {0, 0, 0, 16, 112, 0, 0, 0},
                                   {0, 0, 0, 8, 120, 0, 0, 0}},
                                  {{0, 0, 0, 128, 0, 0, 0, 0},
                                   {0, 0, -4, 126, 8, -2, 0, 0},
                                   {0, 0, -8, 122, 18, -4, 0, 0},
                                   {0, 0, -10, 116, 28, -6, 0, 0},
                                   {0, 0, -12, 110, 38, -8, 0, 0},
                                   {0, 0, -12, 102, 48, -10, 0, 0},
                                   {0, 0, -14, 94, 58, -10, 0, 0},
                                   {0, 0, -12, 84, 66, -10, 0, 0},
                                   {0, 0, -12, 76, 76, -12, 0, 0},
                                   {0, 0, -10, 66, 84, -12, 0, 0},
                                   {0, 0, -10, 58, 94, -14, 0, 0},
                                   {0, 0, -10, 48, 102, -12, 0, 0},
                                   {0, 0, -8, 38, 110, -12, 0, 0},
                                   {0, 0, -6, 28, 116, -10, 0, 0},
                                   {0, 0, -4, 18, 122, -8, 0, 0},
                                   {0, 0, -2, 8, 126, -4, 0, 0}},
                                  {{0, 0, 0, 128, 0, 0, 0, 0},
                                   {0, 0, 30, 62, 34, 2, 0, 0},
                                   {0, 0, 26, 62, 36, 4, 0, 0},
                                   {0, 0, 22, 62, 40, 4, 0, 0},
                                   {0, 0, 20, 60, 42, 6, 0, 0},
                                   {0, 0, 18, 58, 44, 8, 0, 0},
                                   {0, 0, 16, 56, 46, 10, 0, 0},
                                   {0, 0, 14, 54, 48, 12, 0, 0},
                                   {0, 0, 12, 52, 52, 12, 0, 0},
                                   {0, 0, 12, 48, 54, 14, 0, 0},
                                   {0, 0, 10, 46, 56, 16, 0, 0},
                                   {0, 0, 8, 44, 58, 18, 0, 0},
                                   {0, 0, 6, 42, 60, 20, 0, 0},
                                   {0, 0, 4, 40, 62, 22, 0, 0},
                                   {0, 0, 4, 36, 62, 26, 0, 0},
                                   {0, 0, 2, 34, 62, 30, 0, 0}}};
unsigned kernel(unsigned filter, unsigned span) {
    return span > 4 || filter == 3 ? filter : (filter == 1 ? 5 : 4);
}
} // namespace
static void predict(const Av1Sequence &s, const Av1FramePrefix &f, const Av1LeafPrefix &p, const Av1ResidualTx &t,
                    std::span<std::uint16_t> dst, unsigned width, unsigned height, int *intermediate = nullptr) {
    auto &src = *p.reference;
    require(t.plane < src.plane_count, "AV1 invalid reference plane");
    auto &plane = src.planes[t.plane];
    auto g = av1_coeff_geometry(t.size);
    const bool scaled = src.frame.upscaled_width != f.width || src.frame.height != f.height;
    if (scaled || p.displacement.row || p.displacement.col) {
        const unsigned sx = t.plane ? s.sx : 0, sy = t.plane ? s.sy : 0;
        // AV1 7.11.3.3: separate Q14 scale factors, Q10 sampling
        // coordinates. Round the origin once and advance by a fixed step.
        auto scale = [](unsigned ref, unsigned cur) {
            require(ref && cur && ref <= 2 * cur && cur <= 16 * ref, "AV1 reference scale");
            return int(((std::int64_t(ref) << 14) + cur / 2) / cur);
        };
        auto origin = [](unsigned pos, int mv, unsigned sub, int factor) {
            std::int64_t center = std::int64_t(pos) * 64 + mv * (2 >> sub) + 8;
            auto value = center * factor - (8 << 14);
            return int(value < 0 ? -((-value + 128) >> 8) : ((value + 128) >> 8)) + 32;
        };
        int fx = scale(src.frame.upscaled_width, f.width), fy = scale(src.frame.height, f.height);
        const int x0 = origin(t.col, p.displacement.col, sx, fx), y0 = origin(t.row, p.displacement.row, sy, fy);
        int dx = (fx + 8) >> 4, dy = (fy + 8) >> 4;
        auto &horiz = subpel[kernel(p.interpolation[1], width)];
        auto &vert = subpel[kernel(p.interpolation[0], height)];
        const int shift = s.depth == 12 ? 5 : 3;
        const unsigned rows = unsigned(((y0&1023)+int(g.height-1)*dy)>>10)+8;
        std::vector<int> tmp(rows * g.width);
        for (unsigned y = 0; y < rows; ++y) {
            auto row = std::clamp((y0 >> 10) + int(y) - 3, 0, int(plane.height) - 1);
            for (unsigned x = 0; x < g.width; ++x) {
                const int position = x0 + int(x) * dx;
                auto &weights = horiz[(position >> 6) & 15];
                int sum = 0;
                for (int k = 0; k < 8; ++k) {
                    auto col = std::clamp((position >> 10) - 3 + k, 0, int(plane.width) - 1);
                    sum += plane.samples[size_t(row) * plane.width + col] * weights[k];
                }
                tmp[y * g.width + x] = (sum + (1 << (shift - 1))) >> shift;
            }
        }
        for (unsigned y = 0; y < g.height; ++y) {
            const int position = (y0 & 1023) + int(y) * dy;
            auto &weights = vert[(position >> 6) & 15];
            for (unsigned x = 0; x < g.width; ++x) {
                int sum = 0;
                for (unsigned k = 0; k < 8; ++k)
                    sum += weights[k] * tmp[((position >> 10) + k) * g.width + x];
                if (intermediate) {
                    intermediate[y * g.width + x] = (sum + (1 << (9 - shift))) >> (10 - shift);
                    continue;
                }
                auto pixel = (sum + (1 << (13 - shift))) >> (14 - shift);
                dst[y * g.width + x] = std::uint16_t(std::clamp(pixel, 0, (1 << s.depth) - 1));
            }
        }
        return;
    }
    for (unsigned y = 0; y < g.height; ++y) {
        auto row = std::min(plane.height - 1, 4 * t.row + y);
        for (unsigned x = 0; x < g.width; ++x) {
            auto sample = plane.samples[size_t(row) * plane.width + std::min(plane.width - 1, 4 * t.col + x)];
            if (intermediate)
                intermediate[y * g.width + x] = 16 * sample;
            else
                dst[y * g.width + x] = sample;
        }
    }
}
namespace {
// AV1 section 7.11.3.11. Derive only the requested mask, at the native
// block size. Chroma averages the corresponding luma mask samples.
constexpr unsigned odd[] = {0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,
                            0,  0,  0,  0,  0,  0,  1,  2,  6,  18, 37, 53, 60, 63, 64, 64, 64, 64, 64, 64, 64, 64,
                            64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64};
constexpr unsigned even[] = {0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,
                             0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  1,  4,  11, 27,
                             46, 58, 62, 63, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
                             64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64};
constexpr unsigned vertical[] = {0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,
                                 0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  2,  7,  21,
                                 43, 57, 62, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64,
                                 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64};
constexpr unsigned weights[] = {
    60, 58, 56, 54, 52, 50, 48, 47, 45, 44, 42, 41, 39, 38, 37, 35, 34, 33, 32, 31, 30, 29, 28, 27, 26, 25,
    24, 23, 22, 22, 21, 20, 19, 19, 18, 18, 17, 16, 16, 15, 15, 14, 14, 13, 13, 12, 12, 12, 11, 11, 10, 10,
    10, 9,  9,  9,  8,  8,  8,  8,  7,  7,  7,  7,  6,  6,  6,  6,  6,  5,  5,  5,  5,  5,  4,  4,  4,  4,
    4,  4,  4,  4,  3,  3,  3,  3,  3,  3,  3,  3,  3,  2,  2,  2,  2,  2,  2,  2,  2,  2,  2,  2,  2,  2,
    2,  2,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1,  1};
constexpr unsigned codebook[3][16][3] = {{
                                             {3, 4, 4},
                                             {2, 4, 4},
                                             {4, 4, 4},
                                             {5, 4, 4},
                                             {1, 4, 2},
                                             {1, 4, 4},
                                             {1, 4, 6},
                                             {0, 4, 4},
                                             {3, 4, 2},
                                             {3, 4, 6},
                                             {5, 4, 2},
                                             {5, 4, 6},
                                             {2, 2, 4},
                                             {2, 6, 4},
                                             {4, 2, 4},
                                             {4, 6, 4},
                                         },
                                         {
                                             {3, 4, 4},
                                             {2, 4, 4},
                                             {4, 4, 4},
                                             {5, 4, 4},
                                             {0, 2, 4},
                                             {0, 4, 4},
                                             {0, 6, 4},
                                             {1, 4, 4},
                                             {3, 4, 2},
                                             {3, 4, 6},
                                             {5, 4, 2},
                                             {5, 4, 6},
                                             {2, 2, 4},
                                             {2, 6, 4},
                                             {4, 2, 4},
                                             {4, 6, 4},
                                         },
                                         {
                                             {3, 4, 4},
                                             {2, 4, 4},
                                             {4, 4, 4},
                                             {5, 4, 4},
                                             {1, 4, 2},
                                             {1, 4, 6},
                                             {0, 2, 4},
                                             {0, 6, 4},
                                             {3, 4, 2},
                                             {3, 4, 6},
                                             {5, 4, 2},
                                             {5, 4, 6},
                                             {2, 2, 4},
                                             {2, 6, 4},
                                             {4, 2, 4},
                                             {4, 6, 4},
                                         }};

unsigned mask_value(unsigned direction, int x, int y) {
    if (direction & 1)
        std::swap(x, y);
    if (direction < 2)
        return vertical[x];
    if (direction >= 4)
        x = 63 - x;
    int pos = std::clamp(x - 16 + (y + 1) / 2, 0, 63);
    auto v = (y & 1 ? odd : even)[pos];
    return direction >= 4 ? 64 - v : v;
}
} // namespace
void av1_blend_reference(const Av1PredictionPlane &plane, const Av1Sequence &s, const Av1LeafPrefix &p,
                         const Av1ResidualTx &t, std::span<std::uint16_t> dst) {
    const auto &g = p.geometry;
    const unsigned sx = t.plane ? s.sx : 0, sy = t.plane ? s.sy : 0;
    unsigned bw = g.width * 4, bh = g.height * 4, w = bw >> sx, h = bh >> sy;
    auto tx = av1_coeff_geometry(t.size);
    unsigned col = g.col * 4 >> sx, row = g.row * 4 >> sy;
    unsigned x0 = t.col * 4 - col, y0 = t.row * 4 - row;
    require(bw >= 8 && bh >= 8 && bw <= 32 && bh <= 32 && x0 < w && y0 < h && tx.width <= w - x0 &&
                tx.height <= h - y0,
            "AV1 blend geometry");
    std::array<std::uint16_t, 1024> pred{};
    av1_predict_raster_intra(plane, s.depth, col, row, w, h, p.blend_mode == 3 ? 9 : p.blend_mode, 0, false, false,
                             false, false, std::span(pred).first(w * h));
    const auto &code = codebook[bh > bw ? 0 : bh < bw ? 1 : 2][std::max(0, p.wedge)];
    auto mask = [&](unsigned x, unsigned y) {
        return mask_value(code[0], 32 - (code[1] * bw >> 3) + x, 32 - (code[2] * bh >> 3) + y);
    };
    bool invert = false;
    if (p.wedge >= 0) {
        unsigned total = 0;
        for (unsigned i = 0; i < bw; ++i)
            total += mask(i, 0);
        for (unsigned j = 1; j < bh; ++j)
            total += mask(0, j);
        invert = (total + (bw + bh - 1) / 2) / (bw + bh - 1) < 32;
    }
    for (unsigned j = 0; j < tx.height; ++j)
        for (unsigned i = 0; i < tx.width; ++i) {
            unsigned x = x0 + i, y = y0 + j, m = 32;
            if (p.wedge >= 0) {
                unsigned sum = 0;
                for (unsigned r = 0; r <= sy; ++r)
                    for (unsigned c = 0; c <= sx; ++c) {
                        auto value = mask((x << sx) + c, (y << sy) + r);
                        sum += invert ? 64 - value : value;
                    }
                m = (sum + ((1u << (sx + sy)) / 2)) >> (sx + sy);
            } else if (p.blend_mode) {
                unsigned d = p.blend_mode == 1 ? y : p.blend_mode == 2 ? x : std::min(x, y);
                m = weights[d * (128 / std::max(w, h))];
            }
            auto &px = dst[j * tx.width + i];
            px = std::uint16_t((m * pred[y * w + x] + (64 - m) * px + 32) >> 6);
        }
}
void av1_predict_reference(const Av1Sequence &s, const Av1FramePrefix &f, const Av1LeafPrefix &p,
                           const Av1ResidualTx &t, std::span<std::uint16_t> dst) {
    unsigned sx = t.plane ? s.sx : 0, sy = t.plane ? s.sy : 0;
    const auto &g = p.geometry;
    unsigned width = g.width * 4 >> sx, height = g.height * 4 >> sy;
    if (!p.second && p.warp.selected && p.warp.valid && width >= 8 && height >= 8) {
        av1_warp_predict(s, p, t, dst);
        return;
    }
    if (p.second) {
        Av1LeafPrefix q;
        q.reference = p.second;
        q.displacement = p.mv2;
        q.interpolation = p.interpolation;
        std::array<int, 4096> a, b;
        q.warp=p.warp2;
        auto predict_pair=[&](const Av1LeafPrefix& leaf,const Av1ResidualTx& tx,unsigned w,unsigned h,int* out){
            if(leaf.warp.selected&&leaf.warp.valid&&w>=8&&h>=8)
                av1_warp_predict(s,leaf,tx,dst,out);
            else predict(s,f,leaf,tx,dst,w,h,out);
        };
        predict_pair(p,t,width,height,a.data());
        predict_pair(q,t,width,height,b.data());
        auto shape = av1_coeff_geometry(t.size);
        unsigned bw = g.width * 4, bh = g.height * 4;
        unsigned x0 = t.col * 4 - (g.col * 4 >> sx), y0 = t.row * 4 - (g.row * 4 >> sy);
        auto &code = codebook[bh > bw ? 0 : bh < bw ? 1 : 2][std::max(0, p.pair_wedge)];
        auto wedge = [&](unsigned x, unsigned y) {
            return mask_value(code[0], 32 - (code[1] * bw >> 3) + x, 32 - (code[2] * bh >> 3) + y);
        };
        bool invert = p.invert_mask;
        if (p.pair_wedge >= 0) {
            require(bw <= 32 && bh <= 32 && x0 + shape.width <= width && y0 + shape.height <= height,
                    "AV1 wedge geometry");
            unsigned sum = 0;
            for (unsigned i = 0; i < bw; ++i)
                sum += wedge(i, 0);
            for (unsigned j = 1; j < bh; ++j)
                sum += wedge(0, j);
            invert ^= (sum + (bw + bh - 1) / 2) / (bw + bh - 1) < 32;
        }
        auto difference = [&](int delta) {
            int bits = s.depth - 4;
            return std::min(64, 38 + ((std::abs(delta) + (1 << (bits - 1))) >> bits) / 16);
        };
        // Chroma uses the corresponding luma weights even for smaller
        // transforms. Recreate the luma predictors in bounded 4x4 groups.
        std::array<int, 4096> sums{};
        if (p.difference_mask && t.plane) {
            for (unsigned y = 0; y < (shape.height << sy); y += 4)
                for (unsigned x = 0; x < (shape.width << sx); x += 4) {
                    Av1ResidualTx sub{0, (t.row << sy) + y / 4, (t.col << sx) + x / 4, 0, 4, 4, bw, bh};
                    int l[16], r[16];
                    predict_pair(p, sub, bw, bh, l);
                    predict_pair(q, sub, bw, bh, r);
                    for (unsigned j = 0; j < 16; ++j)
                        sums[((y + j / 4) >> sy) * shape.width + ((x + j % 4) >> sx)] += difference(l[j] - r[j]);
                }
        }
        for (unsigned i = 0; i < shape.width * shape.height; ++i) {
            int m = p.pair_weight;
            if (p.pair_wedge >= 0 || p.difference_mask) {
                int sum = sums[i];
                if (p.pair_wedge >= 0) {
                    unsigned x = (x0 + i % shape.width) << sx, y = (y0 + i / shape.width) << sy;
                    for (unsigned j = 0; j <= sy; ++j)
                        for (unsigned k = 0; k <= sx; ++k)
                            sum += wedge(x + k, y + j);
                } else if (!t.plane)
                    sum = difference(a[i] - b[i]);
                // Invert the luma mask before subsampling. Inverting the
                // rounded average gives the other predictor half-way ties.
                if (invert)
                    sum = (64 << (sx + sy)) - sum;
                m = (sum + ((1 << (sx + sy)) / 2)) >> (sx + sy);
            }
            dst[i] = std::uint16_t(std::clamp((m * a[i] + (64 - m) * b[i] + 512) >> 10, 0, (1 << s.depth) - 1));
        }
        return;
    }
    predict(s, f, p, t, dst, width, height);
    if (!p.overlap)
        return;
    const auto &v = *p.overlap;
    // A subsampled chroma unit can cover two or four independent inter
    // blocks. If one is intra the current vector owns the entire unit.
    if (g.width == 1 || g.height == 1) {
        if (!t.plane || (width >= 4 && height >= 4))
            return;
        const unsigned r0 = (g.row >> sy) << sy, c0 = (g.col >> sx) << sx;
        for (unsigned r = 0; r < std::max(g.height, 1u << sy); ++r)
            for (unsigned c = 0; c < std::max(g.width, 1u << sx); ++c) {
                if (r0 + r >= f.mi_rows || c0 + c >= f.mi_cols ||
                    !v.neighbors[size_t(r0 + r) * f.mi_cols + c0 + c])
                    return;
            }
        auto tx = av1_coeff_geometry(t.size);
        for (unsigned r = 0; r < 1u + (height < 4); ++r)
            for (unsigned c = 0; c < 1u + (width < 4); ++c) {
                if (!r && !c && r0 == g.row && c0 == g.col)
                    continue;
                auto idx = size_t(r0 + r) * f.mi_cols + c0 + c;
                auto id = v.neighbors[idx];
                Av1LeafPrefix q;
                q.reference = &v.refs[id - 1]->raster;
                q.displacement = v.motion[idx].mv;
                q.interpolation = v.filters.empty() ? p.interpolation : v.filters[idx];
                std::array<std::uint16_t, 4096> tmp;
                predict(s, f, q, t, tmp, width, height);
                unsigned x = c * width, y = r * height;
                for (unsigned j = y; j < std::min(y + height, tx.height); ++j)
                    for (unsigned i = x; i < std::min(x + width, tx.width); ++i)
                        dst[j * tx.width + i] = tmp[j * tx.width + i];
            }
        return;
    }
    constexpr unsigned masks[] = {0,  0,  45, 64, 39, 50, 59, 64, 36, 42, 48, 53, 57, 61, 64, 64,
                                  34, 37, 40, 43, 46, 49, 52, 54, 56, 58, 60, 61, 64, 64, 64, 64,
                                  33, 35, 36, 38, 40, 41, 43, 44, 45, 47, 48, 50, 51, 52, 53, 55,
                                  56, 57, 58, 59, 60, 60, 61, 62, 64, 64, 64, 64, 64, 64, 64, 64};
    static_assert(std::size(masks) == 64);
    const auto tx = av1_coeff_geometry(t.size);
    const auto x0 = 4 * t.col, y0 = 4 * t.row;
    // AV1 7.11.3.9 compares the plane block size enum with BLOCK_8X8.
    // 4x16 and 16x4 join the above pass, unlike 4x4, 4x8 and 8x4.
    for (bool left : {false, true}) {
        if (left ? g.col==v.tile.mi_x0 : (g.row==v.tile.mi_y0 || width * height < 64))
            continue;
        unsigned len = left ? g.height : g.width;
        unsigned limit = std::min(4u, unsigned(std::countr_zero(len)));
        for (unsigned i = 0; i < len && limit;) {
            unsigned r = left ? (g.row + i) | 1u : g.row - 1, c = left ? g.col - 1 : (g.col + i) | 1u;
            if (r >= f.mi_rows || c >= f.mi_cols)
                break;
            auto index = size_t(r) * f.mi_cols + c;
            auto ref = v.neighbors[index];
            auto &cell = v.motion[index];
            unsigned step = std::clamp<unsigned>(left ? cell.height : cell.width, 2, 16);
            unsigned x = (4 * (g.col + (left ? 0 : i))) >> sx, y = (4 * (g.row + (left ? i : 0))) >> sy;
            i += step;
            if (!ref)
                continue;
            --limit;
            unsigned w = left ? std::min(width / 2, 32u >> sx) : std::min(width, 4 * step >> sx);
            unsigned h = left ? std::min(height, 4 * step >> sy) : std::min(height / 2, 32u >> sy);
            if (x >= x0 + tx.width || y >= y0 + tx.height || x + w <= x0 || y + h <= y0)
                continue;
            Av1LeafPrefix q;
            q.reference = &v.refs[ref - 1]->raster;
            q.displacement = cell.mv;
            q.interpolation = v.filters.empty() ? p.interpolation : v.filters[index];
            std::array<std::uint16_t, 4096> tmp;
            predict(s, f, q, t, tmp, w, h);
            for (unsigned j = std::max(y, y0); j < std::min(y + h, y0 + tx.height); ++j)
                for (unsigned k = std::max(x, x0); k < std::min(x + w, x0 + tx.width); ++k) {
                    unsigned pos = (j - y0) * tx.width + k - x0;
                    unsigned weight = masks[left ? w + k - x : h + j - y];
                    dst[pos] = std::uint16_t((dst[pos] * weight + tmp[pos] * (64 - weight) + 32) >> 6);
                }
        }
    }
}
std::shared_ptr<const Av1Picture> Av1Video::decode(Bytes bytes, bool layered,unsigned point) {
    return decode_sample(bytes,layered,point,false);
}
std::shared_ptr<const Av1Picture> Av1Video::decode_sample(Bytes bytes,bool layered,unsigned point,bool mask) {
    std::shared_ptr<const Av1Picture> output;
    bool hiddenMask=false;
    bool need_key = false;
    unsigned spatial = 0, temporal = 0;
    auto units = parse_av1_obus(bytes);
    for (size_t u = 0; u < units.size(); ++u) {
        const auto &o = units[u];
        auto payload = bytes.subspan(o.payload_offset, o.payload_size);
        require(!o.spatial_id || layered, "AV1 invalid layer");
        if (o.type == 1) {
            require(!o.temporal_id && !o.spatial_id && payload.size() <= 65536 && !need_key, "AV1 invalid header");
            header_.assign(bytes.begin() + o.offset, bytes.begin() + o.payload_offset + o.payload_size);
            need_key = true;
            continue;
        }
        if (o.type == 2 || o.type == 15 || o.type == 5)
            continue;
        require(!header_.empty() && (o.type == 6 || o.type == 3), "AV1 missing sequence or unsupported unit");
        const auto seq = parse_av1_obus(header_).front();
        auto s = av1_layer_sequence(Bytes(header_).subspan(seq.payload_offset),point,o.spatial_id,o.temporal_id);
        require(!s.reduced, "AV1 video sequence flags");
        if(s.operating_mask&&(!(s.operating_mask&(1u<<o.temporal_id))||
                              !(s.operating_mask&(256u<<o.spatial_id)))){
            require(layered && point && o.extension,"AV1 layer outside operating point");
            if(o.type==3)while(u+1<units.size()&&units[u+1].type==4){
                const auto& group=units[++u];
                require(group.spatial_id==o.spatial_id&&group.temporal_id==o.temporal_id,
                        "AV1 excluded tile layer mismatch");
            }
            continue;
        }
        Bits bits{payload};
        if (bits.read()) {
            const auto slot = bits.read(3);
            bits.read(s.presentation_bits);
            require(!need_key && (!output || (layered && o.spatial_id>spatial && o.temporal_id==temporal)) &&
                    slots_[slot] && slots_[slot]->showable && slots_[slot]!=shownKey_.lock() && o.type == 3,
                    "AV1 invalid show-existing reference");
            if (s.frame_id_present)
                require(bits.read(s.frame_id_length) == slots_[slot]->raster.frame.current_frame_id,
                        "AV1 display frame ID");
            require(bits.read() && payload.size() == (bits.offset + 7) / 8, "AV1 trailing bit");
            while (bits.offset % 8)
                require(!bits.read(), "AV1 show-existing padding");
            spatial=o.spatial_id; temporal=o.temporal_id;
            output = slots_[slot];
            // Showing a hidden KEY_FRAME refreshes every slot. Unlike a
            // showable inter picture, that key cannot be shown a second time.
            if(output->key){
                slots_.fill(output);
                shownKey_=output;
            }
            continue;
        }
        if (o.type == 3) {
            require(u + 1 < units.size() && units[u + 1].type == 4, "AV1 missing tile group");
            while (u + 1 < units.size() && units[u + 1].type == 4) {
                auto &group = units[++u];
                require(group.temporal_id == o.temporal_id && group.spatial_id == o.spatial_id,
                        "AV1 tile layer mismatch");
            }
        }
        const auto type = bits.read(2);
        require(!need_key || type == 0, "AV1 predictive frame type");
        Av1VideoFrame frame;
        auto &f = frame.geometry;
        const bool intra=type==0||type==2, switching=type==3;
        frame.inter=!intra;
        frame.show=bits.read();
        if(frame.show)bits.read(s.presentation_bits);
        frame.showable=frame.show ? type!=0 : bits.read()!=0;
        f.error_resilient=switching||(!type&&frame.show)||bits.read();
        f.disable_cdf=bits.read();
        f.screen_tools=s.screen_tools==2?bits.read():s.screen_tools;
        if(f.screen_tools)frame.integer=s.integer_mv==2?bits.read():s.integer_mv;
        if(s.frame_id_present)f.current_frame_id=bits.read(s.frame_id_length);
        f.size_override=switching||bits.read();
        f.order_hint=bits.read(s.order_hint_bits);
        frame.primary=(f.error_resilient||intra)?7:bits.read(3);
        if(s.removal_bits && bits.read())
            for(unsigned i=0;i<s.model_present;++i)bits.read(s.removal_bits);
        frame.refresh=(switching||(!type&&frame.show))?255:bits.read(8);
        require(type!=2||frame.refresh!=255,"AV1 intra-only refresh");
        if(!type&&frame.show)slots_.fill(nullptr);
        if((frame.inter||frame.refresh!=255)&&f.error_resilient&&s.order_hint){
            for(auto& slot:slots_){
                unsigned hint=bits.read(s.order_hint_bits);
                if(slot&&slot->raster.frame.order_hint!=hint)slot.reset();
            }
        }
        if(frame.inter){
            const bool shortRefs = s.order_hint && bits.read();
            if (shortRefs) {
                // AV1 7.8: LAST and GOLDEN are explicit. Order the other
                // slots relative to this frame, including order-hint wrap.
                std::array<int, 8> delta{};
                std::array<bool, 8> used{};
                for (unsigned i = 0; i < 8; ++i) {
                    require(bool(slots_[i]), "AV1 missing short reference");
                    delta[i] = distance(slots_[i]->raster.frame.order_hint, f.order_hint, s.order_hint_bits);
                }
                auto &ids = frame.ref_slot;
                ids.fill(8);
                ids[0] = bits.read(3);
                ids[3] = bits.read(3);
                used[ids[0]] = used[ids[3]] = true;
                require(delta[ids[0]] < 0 && delta[ids[3]] < 0, "AV1 invalid past reference");
                auto choose = [&](unsigned ref, bool future, bool latest) {
                    unsigned best = 8;
                    for (unsigned i = 0; i < 8; ++i)
                        if (!used[i] && future == (delta[i] >= 0) &&
                            (best == 8 || (latest ? delta[i] >= delta[best] : delta[i] < delta[best])))
                            best = i;
                    if (best < 8) {
                        used[best] = true;
                        ids[ref] = best;
                    }
                };
                choose(6, true, true);
                choose(4, true, false);
                choose(5, true, false);
                for (unsigned k : {1u, 2u, 4u, 5u, 6u})
                    if (ids[k] == 8)
                        choose(k, false, true);
                unsigned oldest = unsigned(std::min_element(delta.begin(), delta.end()) - delta.begin());
                for (auto &id : ids)
                    if (id == 8)
                        id = oldest;
            }
            for (unsigned i=0;i<7;++i) {
                if(!shortRefs)frame.ref_slot[i]=bits.read(3);
                frame.refs[i]=slots_[frame.ref_slot[i]].get();
                require(frame.refs[i], "AV1 missing reference");
                if (s.frame_id_present) {
                    unsigned delta = bits.read(s.delta_frame_id_length) + 1;
                    unsigned id = (f.current_frame_id - delta) & ((1u << s.frame_id_length) - 1);
                    require(id == frame.refs[i]->raster.frame.current_frame_id, "AV1 reference ID mismatch");
                }
            }
        }
        const Av1FramePrefix *inherited = nullptr;
        if (frame.inter && f.size_override && !f.error_resilient)
            for (auto ref : frame.refs)
                if (bits.read()) {
                    inherited = &ref->raster.frame;
                    break;
                }
        f.upscaled_width = inherited         ? inherited->upscaled_width
                           : f.size_override ? bits.read(s.width_bits) + 1
                                             : s.max_width;
        f.height = inherited ? inherited->height : f.size_override ? bits.read(s.height_bits) + 1 : s.max_height;
        require(f.upscaled_width <= s.max_width && f.height <= s.max_height, "AV1 predictive geometry");
        f.use_superres = s.superres && bits.read();
        f.superres_denom = f.use_superres ? bits.read(3) + 9 : 8;
        f.width = (f.upscaled_width * 8 + f.superres_denom / 2) / f.superres_denom;
        require(f.width > 0, "AV1 zero frame width");
        f.mi_cols = 2 * ((f.width + 7) / 8);
        f.mi_rows = 2 * ((f.height + 7) / 8);
        f.render_different=!inherited&&bits.read();
        f.render_width=inherited?inherited->render_width:f.render_different?bits.read(16)+1:f.upscaled_width;
        f.render_height=inherited?inherited->render_height:f.render_different?bits.read(16)+1:f.height;
        if(intra){
            if(f.screen_tools && f.upscaled_width==f.width)f.intrabc=bits.read();
        }else{
            frame.high_precision = !frame.integer && bits.read();
            frame.filter = bits.read() ? 4 : bits.read(2);
            if (s.order_hint) {
                int past = -65536, future = 65536, older = -65536;
                unsigned a = 0, b = 0, c = 0;
                const unsigned m = 1u << s.order_hint_bits;
                for (unsigned i = 0; i < 7; ++i) {
                    int delta = int((frame.refs[i]->raster.frame.order_hint - f.order_hint + m / 2) & (m - 1)) -
                                int(m / 2);
                    if (delta < 0 && delta > past) {
                        older = past;
                        c = a;
                        past = delta;
                        a = i + 1;
                    } else if (delta < past && delta > older) {
                        older = delta;
                        c = i + 1;
                    }
                    if (delta > 0 && delta < future) {
                        future = delta;
                        b = i + 1;
                    }
                }
                if (!b)
                    b = c;
                if (a && b)
                    frame.skip_pair = {std::min(a, b), std::max(a, b)};
            }
            frame.motion_switch = bits.read();
            frame.temporal = !f.error_resilient && s.ref_frame_mvs && bits.read();
        }
        f.disable_end_cdf = f.disable_cdf || bits.read();
        f.tile_info_bit_offset = bits.offset;
        need_key = false;
        const auto pixels = std::uint64_t(f.upscaled_width) * f.height;
        work_ += pixels;
        // Count distinct live references, not refresh slots. A key frame
        // can populate all eight. Keep the former 9 x 4 Mi aggregate cap.
        auto live = pixels;
        for (auto it = slots_.begin(); it != slots_.end(); ++it) {
            if (!*it || std::find(slots_.begin(), it, *it) != it)
                continue;
            const auto& ref = (*it)->raster.frame;
            live += std::uint64_t(ref.upscaled_width) * ref.height;
        }
        // Up to 16 Mi pixels for monochrome and 4:2:0. The same live
        // reference budget applies to all layers. A shown lower layer
        // that was not refreshed can otherwise pin another full raster.
        if(output&&std::find(slots_.begin(),slots_.end(),output)==slots_.end()){
            const auto& lower=output->raster.frame;
            live+=std::uint64_t(lower.upscaled_width)*lower.height;
        }
        const unsigned limit=s.mono||(s.sx&&s.sy)?16:12;
        require(pixels <= limit * 1024 * 1024 && live <= 36 * 1024 * 1024 &&
                work_ <= 512 * 1024 * 1024, "AV1 video pixel budget");
        std::vector<std::uint8_t> data = header_;
        data.push_back(o.type==6?0x32:0x1a);
        // The inner decoder processes a single picture. Strip the
        // validated layer extension from its header and each tile group.
        data.insert(data.end(),bytes.begin()+o.offset+1+o.extension,
                    bytes.begin()+o.payload_offset+o.payload_size);
        if(o.type==3){
            for(size_t k=(&o-units.data())+1;k<=u;++k){
                const auto &group=units[k];
                data.push_back(std::uint8_t(bytes[group.offset]&0xfbu));
                data.insert(data.end(),bytes.begin()+group.offset+1+group.extension,
                            bytes.begin()+group.payload_offset+group.payload_size);
            }
        }
        auto result = std::make_shared<Av1Picture>();
        if (frame.temporal)
            frame.project_field(s.order_hint_bits);
        result->raster = decode_av1_video_frame(data, frame);
        if(mask){
            require(result->raster.sequence.mono,"AV1 invalid opacity plane");
            hiddenMask|=!frame.show;
        }
        result->entropy = std::move(frame.saved);
        require(bool(result->entropy),"AV1 absent context tile");
        result->grain=std::move(frame.grain);
        result->quant=frame.quant;
        result->segments=std::move(frame.segments);
        result->filter=frame.loop;
        result->showable = frame.showable;
        result->key = type==0;
        if (frame.inter) {

            for (unsigned i = 0; i < 7; ++i)
                result->hints[i] = frame.refs[i]->raster.frame.order_hint;
            if (s.ref_frame_mvs)
                frame.save_field(*result, s.order_hint_bits);
        }
        for (unsigned i = 0; i < 8; ++i)
            if (frame.refresh & (1u << i))
                slots_[i] = result;
        if (frame.show) {
            require(!output || (layered && o.spatial_id > spatial && o.temporal_id==temporal), "AV1 multiple visible frames per sample");
            spatial=o.spatial_id; temporal=o.temporal_id;
            output = result;
        }
    }
    require((output || hiddenMask) && !need_key, "AV1 missing display frame");
    return output;
}
} // namespace cpv
