// Observes real virtual-file reads; neither original nor native search is mocked.
// The original WindowBuf source and its operand expression remain unchanged.
#ifdef NATIVE_APP_COMMAND_LINE
#include "../source/native_core/ByteWindow.h"
#else
#include "WindowBuf.h"
#endif
struct ObservedWindowRead { std::uint64_t offset; std::uint32_t bytes; };
#ifdef NATIVE_APP_COMMAND_LINE
class ObservedWindowFile final : public jpegsnoop::core::RandomAccessReader {
    jpegsnoop::core::ReadOnlyFileReader file;
public:
    std::vector<ObservedWindowRead> reads;
    bool Open(const wchar_t* path) {
        jpegsnoop::core::IoError error{}; return file.Open({path,{}},error);
    }
    std::uint64_t Size() const noexcept override { return file.Size(); }
    jpegsnoop::core::ReadResult ReadAt(std::uint64_t offset,std::span<std::uint8_t> destination) override {
        const auto result=file.ReadAt(offset,destination);
        reads.push_back({offset,static_cast<std::uint32_t>(result.bytes)});
        return result;
    }
};
#else
class ObservedWindowFile final : public CFile {
public:
    std::vector<ObservedWindowRead> reads;
    UINT Read(void* destination,UINT count) override {
        const auto offset=CFile::GetPosition();
        const auto received=CFile::Read(destination,count);
        reads.push_back({offset,received}); return received;
    }
};
#endif
static int ObserveWindowSearch(const wchar_t* destination,const wchar_t* input,
                               unsigned start,bool forward) {
    ObservedWindowFile file;
#ifdef NATIVE_APP_COMMAND_LINE
    if (!file.Open(input)) return 217;
    jpegsnoop::core::NativeWindow owned;
    auto* window=&owned;
    window->BufFileSet(&file);
    std::uint32_t found=0;
#else
    if (!file.Open(input,CFile::modeRead|CFile::shareDenyWrite)) return 217;
    // The frozen class has a known scalar-delete-of-array destructor. Preserve
    // this oracle instance until original harness exit, as its P3 gate does.
    auto* window=new CwindowBuf;
    window->BufFileSet(&file);
    unsigned long found=0;
#endif
    window->BufLoadWindow(0);
    window->ResetSignatureSearchStats();
    const bool match=window->BufSearch(start,0xffd8ff,3,forward,found);
    const bool okay=window->GetBufOk();
    const auto skipped=window->GetSignatureSkipBytes();
    window->BufFileUnset();
    FILE* output=nullptr;
    if (_wfopen_s(&output,destination,L"wbx") || !output) return 218;
    try {
        CommandNumber(output,0x31574e44); CommandNumber(output,match?1u:0u);
        CommandNumber(output,static_cast<std::uint32_t>(found)); CommandNumber(output,okay?1u:0u);
        CommandNumber(output,static_cast<std::uint32_t>(skipped));
        CommandNumber(output,static_cast<std::uint32_t>(skipped>>32));
        CommandNumber(output,static_cast<std::uint32_t>(file.reads.size()));
        for (const auto& read:file.reads) {
            CommandNumber(output,static_cast<std::uint32_t>(read.offset));
            CommandNumber(output,static_cast<std::uint32_t>(read.offset>>32));
            CommandNumber(output,read.bytes);
        }
    } catch (...) { std::fclose(output); throw; }
    return std::fclose(output)?219:0;
}
