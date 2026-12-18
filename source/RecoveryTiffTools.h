// Bounded-memory TIFF metadata reads. No image bytes are modified here.
// GPL-2.0-or-later.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <limits>
#include <vector>

namespace recoverytiff {

// Integral arrays are views of the input, not allocations derived from an
// untrusted count. Each view keeps at most 4 KiB of independently cached data.
template <typename Reader>
class IntegralArray {
public:
    bool Initialize(const Reader& reader, const unsigned char* entry,
        unsigned unit, std::uint64_t count, std::uint64_t bytes,
        std::uint64_t offset, unsigned inlineBytes, unsigned inlineAt)
    {
        present_ = false;
        if (!unit || !count || count > (std::numeric_limits<std::uint64_t>::max)() / unit ||
            count * unit != bytes) return false;
        if (bytes > inlineBytes &&
            (offset > reader.limit || bytes > reader.limit - offset)) return false;
        reader_ = &reader;
        unit_ = unit;
        count_ = count;
        offset_ = offset;
        inline_ = bytes <= inlineBytes;
        if (inline_) std::memcpy(inlineData_, entry + inlineAt, static_cast<std::size_t>(bytes));
        cachedFirst_ = count;
        cachedCount_ = 0;
        present_ = true;
        return true;
    }
    std::uint64_t Size() const { return present_ ? count_ : 0; }
    std::uint64_t Offset() const { return offset_; }
    unsigned Unit() const { return unit_; }
    bool Inline() const { return inline_; }
    bool Get(std::uint64_t index, std::uint64_t& value) const {
        if (!present_ || index >= count_) return false;
        if (inline_) {
            value = reader_->Num(inlineData_ + static_cast<std::size_t>(index * unit_), unit_);
            return true;
        }
        if (index < cachedFirst_ || index - cachedFirst_ >= cachedCount_) {
            cachedFirst_ = index;
            cachedCount_ = std::min<std::uint64_t>(4096 / unit_, count_ - index);
            const std::size_t bytes = static_cast<std::size_t>(cachedCount_ * unit_);
            cache_.resize(bytes);
            if (!reader_->Get(offset_ + index * unit_, cache_.data(), bytes)) {
                cachedCount_ = 0;
                return false;
            }
        }
        value = reader_->Num(cache_.data() +
            static_cast<std::size_t>((index - cachedFirst_) * unit_), unit_);
        return true;
    }
private:
    const Reader* reader_ = nullptr;
    unsigned unit_ = 0;
    std::uint64_t count_ = 0, offset_ = 0;
    bool present_ = false, inline_ = false;
    unsigned char inlineData_[8] = {};
    mutable std::vector<unsigned char> cache_;
    mutable std::uint64_t cachedFirst_ = 0, cachedCount_ = 0;
};

// IFD tables can legally contain more than 8192 entries. Read 64 KiB windows
// rather than trusting a BigTIFF count as the size of one allocation.
template <typename Reader>
class Entries {
public:
    Entries(const Reader& reader, std::uint64_t start,
        std::uint64_t count, unsigned unit) : reader_(reader),
        start_(start), count_(count), unit_(unit), cachedFirst_(count) {}
    const unsigned char* Get(std::uint64_t index) {
        if (index >= count_) return nullptr;
        if (index < cachedFirst_ || index - cachedFirst_ >= cachedCount_) {
            cachedFirst_ = index;
            cachedCount_ = std::min<std::uint64_t>(65536 / unit_, count_ - index);
            const std::size_t bytes = static_cast<std::size_t>(cachedCount_ * unit_);
            cache_.resize(bytes);
            if (!reader_.Get(start_ + index * unit_, cache_.data(), bytes)) {
                cachedCount_ = 0;
                return nullptr;
            }
        }
        return cache_.data() + static_cast<std::size_t>((index - cachedFirst_) * unit_);
    }
private:
    const Reader& reader_;
    std::uint64_t start_, count_;
    unsigned unit_;
    std::uint64_t cachedFirst_, cachedCount_ = 0;
    std::vector<unsigned char> cache_;
};

} // namespace recoverytiff
