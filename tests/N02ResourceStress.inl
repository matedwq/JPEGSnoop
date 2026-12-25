// N0.2c1 deterministic bounded mutation and input-range stress.
// Included only by the actual runtime validation test; no product code.
struct StressSeed {
    const char* name;
    app::ValidationRoute route;
    Bytes data;
};

std::uint64_t StressDigest(const Bytes& bytes) noexcept {
    std::uint64_t h = 14695981039346656037ull;
    for (auto b : bytes) h = (h ^ b) * 1099511628211ull;
    return h;
}
std::string StressHex(const Bytes& bytes) {
    constexpr char digits[]="0123456789abcdef";
    std::string hex; hex.reserve(bytes.size()*2);
    for (auto b : bytes) { hex.push_back(digits[b>>4]); hex.push_back(digits[b&15]); }
    return hex;
}
void StressRangeControls(const fs::path& root, std::ostream& out) {
    namespace core = jpegsnoop::core;
    Bytes bytes(64);
    for (unsigned i=0;i<64;++i) bytes[i]=static_cast<std::uint8_t>(i*13+5);
    const auto file=root/"range.bin";
    Write(file,bytes);
    core::ReadOnlyInput input;
    core::IoError err{};
    Require(input.Open({app::Wide(file.c_str()),64},err),"range open");
    constexpr auto max=std::numeric_limits<std::uint64_t>::max();
    constexpr std::array<std::uint64_t,8> values{0,1,32,63,64,65,max-1,max};
    for (auto offset:values) for (auto count:values) {
        std::array<std::byte,64> buffer; buffer.fill(std::byte{0xa5});
        const auto n=static_cast<std::size_t>(count<=64?count:1);
        const bool expected=offset<=64 && count<=64-offset;
        const bool actual=input.Read({offset,count},std::span(buffer).first(n),err);
        Require(actual==expected && (actual?err==core::IoError::none:err==core::IoError::invalid_range),
                "range contract");
        for (std::size_t i=0;i<buffer.size();++i) {
            const auto want=actual && i<n?static_cast<std::byte>(bytes[static_cast<std::size_t>(offset)+i]):std::byte{0xa5};
            Require(buffer[i]==want,"range bytes or rejected destination changed");
        }
        out<<"{\"kind\":\"range\",\"offset\":"<<offset<<",\"count\":"<<count
           <<",\"accepted\":"<<std::boolalpha<<actual<<"}\n";
    }
    Require(Read(file)==bytes,"range source modified");
    input.Close();
}

int ResourceStress(const fs::path& root) {
    using R=app::ValidationRoute;
    using S=codec::Status;
    Require(fs::create_directories(root),"fresh stress directory required");
    std::ofstream out(root/"stress.jsonl",std::ios::binary);
    Require(static_cast<bool>(out),"stress evidence open");
    StressRangeControls(root,out);
    p53::Fixture psd,psb; psd.build(); psb.version=2; psb.build();
    std::vector<StressSeed> seeds{
        {"png",R::png,p51::png()}, {"apng",R::apng,p51::png(true,true)},
        {"bmp",R::bmp,p51::bmp()}, {"gif",R::gif,p51::gif()},
        {"webp",R::webp,p51::webp()}, {"webp_anim",R::webp,p51::webp(true)},
        {"tiff",R::tiff,p52::build({p52::Spec{}}).bytes},
        {"psd",R::psd,psd.bytes}, {"psb",R::psb,psb.bytes}
    };
    app::ImageValidation service;
    const auto path=root/"mutation.bin";
    unsigned cases=0;
    const auto run=[&](const char* seed,std::string_view kind,unsigned index,R route,
                       const Bytes& bytes,bool requireFull,bool denyRead,bool missing=false) {
        std::cout<<"stress "<<seed<<'/'<<kind<<'/'<<index<<std::endl;
        if (missing) fs::remove(path);
        else if (bytes.empty()) {
            std::ofstream empty(path,std::ios::binary);
            Require(static_cast<bool>(empty),"empty input create");
        } else Write(path,bytes);
        const auto before=service.Statistics();
        unsigned calls=0;
        const auto result=service.Verify(app::Wide(path.c_str()),route,[&] {
            ++calls;return "PRESERVED_VERIFIER";
        });
        const auto after=service.Statistics();
        const auto& native=result.native.evidence;
        const auto delta=after.inputBytesRead-before.inputBytesRead;
        const bool full=result.native.Complete();
        Require(calls==(full?0u:1u) && result.usedFallback!=full &&
            result.status==(full?"DECODE_OK":"PRESERVED_VERIFIER"),"fallback contract");
        Require(after.requests==before.requests+1 && after.maximumNativeConcurrency<=1,
                "request/admission contract");
        if (full) Require(app::HasCompletePixelEvidence(native),"false FULL_DECODE");
        if (requireFull) Require(full,"valid seed failed");
        if (denyRead) Require(delta==0 && !full,"rejected input was read or accepted");
        else Require(delta==bytes.size(),"bounded input read mismatch");
        if (missing) Require(!fs::exists(path) && native.reason==codec::Reason::RESOURCE_UNAVAILABLE,
                            "missing input classification");
        else Require(Read(path)==bytes,"source mutation by verifier");
        out<<"{\"kind\":\"case\",\"seed\":"; p51::quoted(out,seed);
        out<<",\"operation\":";p51::quoted(out,kind);
        out<<",\"index\":"<<index<<",\"route\":";p51::quoted(out,app::RouteInfo(route).name);
        out<<",\"input_bytes\":"<<bytes.size()<<",\"input_digest\":"<<StressDigest(bytes)
           <<",\"read_bytes\":"<<delta<<",\"fallback_calls\":"<<calls
           <<",\"admitted\":"<<std::boolalpha<<result.native.admitted<<",\"native\":";
        p51::report(out,native);out<<"}\n";out.flush();
        Require(static_cast<bool>(out),"stress evidence write");
        ++cases;
        return native;
    };
    for (const auto& seed:seeds) {
        Require(!seed.data.empty() && seed.data.size()<65536,"fixture size bound");
        out<<"{\"kind\":\"seed\",\"name\":";p51::quoted(out,seed.name);
        out<<",\"route\":";p51::quoted(out,app::RouteInfo(seed.route).name);
        out<<",\"hex\":";p51::quoted(out,StressHex(seed.data));out<<"}\n";
        run(seed.name,"valid",0,seed.route,seed.data,true,false);
        for (unsigned i=0;i<32;++i) {
            auto bytes=seed.data;bytes.resize(bytes.size()*i/32);
            run(seed.name,"truncate",i,seed.route,bytes,false,bytes.empty());
        }
        for (unsigned i=0;i<64;++i) {
            auto bytes=seed.data;
            bytes[(i*37+11)%bytes.size()]^=static_cast<std::uint8_t>(1u<<(i%8));
            run(seed.name,"flip",i,seed.route,bytes,false,false);
        }
        for (unsigned i=1;i<=8;++i) {
            auto bytes=seed.data; bytes.insert(bytes.end(),i,static_cast<std::uint8_t>(0xa0+i));
            run(seed.name,"append",i,seed.route,bytes,false,false);
        }
    }
    // Exact admission boundary. Trailing bytes may not become native coverage.
    auto limit=p51::png();limit.resize(app::ImageValidation::InputLimit,0);
    auto edge=run("boundary","at_limit",0,R::png,limit,false,false);
    Require(!edge.complete(),"trailing bytes claimed complete at admission limit");
    limit.push_back(0);
    edge=run("boundary","over_limit",0,R::png,limit,false,true);
    Require(edge.reason==codec::Reason::LIMIT_EXCEEDED && !edge.decode_attempted,
            "oversize input classification");
    run("boundary","missing",0,R::png,{},false,true,true);
    Require(cases==948,"fixed case inventory");
    const auto totals=service.Statistics();
    Require(totals.requests==cases && totals.requests==totals.complete+totals.partial+totals.unavailable+totals.failed &&
        totals.fallbacks==totals.requests-totals.complete && totals.maximumNativeConcurrency==1,
        "stress counter conservation");
#ifndef _WIN32
    // True sparse file: read at >4GiB without decoding or allocating its logical size.
    const auto sparse=root/"sparse.bin";
    constexpr std::uint64_t offset=(1ull<<32)+7;
    {
        std::ofstream file(sparse,std::ios::binary);
        file.seekp(static_cast<std::streamoff>(offset)); file.put('Z');
        Require(static_cast<bool>(file),"sparse fixture write");
    }
    namespace core=jpegsnoop::core;
    core::ReadOnlyInput input;core::IoError err{};
    Require(input.Open({app::Wide(sparse.c_str()),offset+1},err),"sparse open");
    std::array<std::byte,1> byte{};
    Require(input.Read({offset,1},byte,err) && byte[0]==std::byte{'Z'},"sparse bounded read");
    input.Close();
    app::ImageValidation sparseService;unsigned calls=0;
    const auto rejected=sparseService.Verify(app::Wide(sparse.c_str()),R::png,[&]{++calls;return "PRESERVED_VERIFIER";});
    Require(!rejected.native.Complete() && calls==1 && rejected.native.evidence.reason==codec::Reason::LIMIT_EXCEEDED &&
        sparseService.Statistics().inputBytesRead==0 && fs::file_size(sparse)==offset+1,"sparse admission");
    fs::remove(sparse);
    out<<"{\"kind\":\"sparse\",\"offset\":"<<offset<<",\"bytes\":"<<offset+1<<",\"read_bytes\":0,\"status\":\"PASS\"}\n";
#endif
    out<<"{\"kind\":\"summary\",\"cases\":"<<cases<<",\"statistics\":";
    Statistics(out,totals);out<<"}\n";out.close();
    Require(static_cast<bool>(out),"stress evidence flush");
    std::cout<<"N0.2c1 deterministic stress PASS: 948 cases, 64 range controls\n";
    return 0;
}
