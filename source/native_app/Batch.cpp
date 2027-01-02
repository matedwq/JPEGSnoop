// Native production Batch orchestration. GPL-2.0-or-later.
// Mechanical migration of JPEGsnoopDoc.cpp / JPEGsnoopCore.cpp behavior from
// P3.5 (0b258c42b4465ef6a43637399e17c08e1aa28b15). The original product files
// remain frozen as the Windows comparison oracle. Complete, bounded native
// pixel verification may replace a supported verifier; every noncomplete
// result retains the original fallback. Repair outputs are grouped by evidence.
#include "Batch.h"
#include "BatchCatalog.h"
#include "LegacyBatchDecoder.h"
#include "NativePaths.h"
#include "ThreadRuntime.h"
#include "../BatchActiveStages.h"
#include "../JpegCarver.h"
#include "../JpegIntegrity.h"
#include "../JpegRepair.h"
#include "../JpegPerformance.h"
#include "../PngRecovery.h"
#include "../WebpRecovery.h"
#include "../TiffDngRecovery.h"
#include "../CameraRawRecovery.h"
#include "../HeifAvifRecovery.h"
#include "../VideoRecovery.h"
#include "../ExtraImageRecovery.h"
#include "../UnifiedSignatureScanner.h"
#include "../ExportSizeRange.h"
#include "../SafeExport.h"
#include "Admission.h"
#include "ReviewRecovery.h"
#include "../LegacyLargeInput.h"
#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <exception>
#include <latch>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <system_error>
#include <thread>
#include <vector>

namespace jpegsnoop::app {
namespace {

struct BatchWorkerContext : BatchRequest {
    const std::atomic<bool>* stopRequested = nullptr;
    Configuration configuration;
    const forensic::SignatureDatabase* signatures = nullptr;
    BatchObserver observer;
};

// The upstream decoder was single-instance because its log and config were
// global. Give each worker thread its own instances instead. The shared
// signature database stays read-only while the GUI blocks editing commands.


// Exactly the same filesystem operation as CJPEGsnoopCore::BuildDirPath,
// without constructing the entire legacy JPEG parser to create folders for
// PNG/RAW/HEIF-only batches.
void BuildBatchDirectoryPath(const std::wstring& outputFile) {
    BuildDirectoryForFile(outputFile);
}

// Keep the filename (including engine, source id and method) unchanged. The
// verification result selects the destination before no-replace publication.
void EnsureRepairDirectory(const std::wstring& stem) {
    const auto folder=stem.substr(0,stem.find_last_of(L"/\\"));
    // A worker may race to create the same directory. The actual open
    // remains exclusive and is the authority on creation and write errors.
    if (!DirectoryExists(folder)) BuildBatchDirectoryPath(folder + L"\\x");
}

std::wstring RepairDestination(const std::wstring& wanted, modernrepair::Grade grade) {
    using G = modernrepair::Grade;
    const wchar_t* group = L"04_unverified";
    switch (grade) {
    case G::verified: group = L"01_verified"; break;
    case G::halfOrMore: group = L"02_partial\\50-100pct"; break;
    case G::underHalf: group = L"02_partial\\under-50pct"; break;
    case G::partial: group = L"02_partial\\unknown"; break;
    case G::structureOnly: group = L"03_structure_only"; break;
    case G::unverified: break;
    }
    const auto split = wanted.find_last_of(L"/\\") + 1;
    const auto folder = wanted.substr(0, split) + group;
    if (!DirectoryExists(folder)) BuildBatchDirectoryPath(folder + L"\\x");
    return folder + L"\\" + wanted.substr(split);
}

// Other format owners close and validate their own unique copy first.
// Move it within the same volume without overwriting any previous result.
template<class Result> bool GroupClosedRepair(Result& result) {
    if (result.outputPath.empty()) return true;
    using G = modernrepair::Grade;
    const auto grade = result.status == "REPAIRED" ? G::verified :
        result.status == "REPAIRED_STRUCTURE_ONLY" ? G::structureOnly : G::unverified;
    const auto target = RepairDestination(result.outputPath, grade);
    for (unsigned attempt=0; attempt<1000000; ++attempt) {
        auto name = safeexport::detail::CandidateName(target, attempt);
        bool exists = false;
        if (safeexport::detail::Publish(result.outputPath, name, exists)) {
            result.outputPath = std::move(name);
            return true;
        }
        if (!exists) break;
    }
    result.status = "IO_ERROR";
    result.detail = "Unable to group repair copy. Retained at the reported path";
    return false;
}

void PostBatchProgress(const BatchObserver& observer, unsigned current, unsigned total,
    const std::wstring& file, bool finishedFile, bool diagnostic = false,
    const std::wstring& activeStage = {}) {
    if (observer.progress) observer.progress(observer.context,
        BatchProgress{current, total, file, activeStage, finishedFile, diagnostic});
}

struct RepairTimes {
    double jpeg=0, png=0, webp=0, tiff=0, raw=0, heif=0, extra=0;
    double stagePng=0, verifyPng=0, publishPng=0;
    void Add(const RepairTimes& t) noexcept {
        stagePng+=t.stagePng; verifyPng+=t.verifyPng; publishPng+=t.publishPng;
        jpeg+=t.jpeg; png+=t.png; webp+=t.webp; tiff+=t.tiff;
        raw+=t.raw; heif+=t.heif; extra+=t.extra;
    }
};

struct BatchPool
{
    BatchActiveStages<std::wstring> activeStages;
	BatchWorkerContext& job;
	ImageValidation validation;
	BatchCatalog& catalog;
	unsigned total;
	bool extractJpg;
	bool extractPng;
	bool extractApng;
	bool extractWebp;
	bool extractTiff;
	bool extractDng;
	std::vector<std::string> rawFormats;
	std::vector<std::string> heifFormats;
	std::vector<std::string> extraFormats;
    std::vector<std::string> videoFormats;
    modernvideo::ExactIndex videoIndex;
    std::mutex videoMutex;
    FILE* videoManifest=nullptr;
    bool videoManifestFailed=false;
    std::atomic<std::uint64_t> videoStreams{0},videoParts{0},videoReused{0},videoSkipped{0};
	std::mutex unifiedReportMutex;
	FILE* unifiedReport;
	std::wstring unifiedReportPath;
	std::atomic<unsigned> unifiedScanned;
	std::atomic<unsigned> unifiedFallbacks;
	std::atomic<unsigned> unifiedBypasses;
	std::atomic<unsigned> next;
	std::atomic<unsigned> finished;
	std::atomic<unsigned> failures;
	std::atomic<std::uint64_t> jpegSizeSkippedModern;
	std::atomic<std::uint64_t> jpegSizeSkippedLegacy;
	std::atomic<std::uint64_t> otherSizeSkipped;
	std::atomic<std::uint64_t> repairedSizeSkipped;
	std::atomic<std::uint32_t> lastNotice;
	std::atomic<std::uint32_t> lastStageNotice;
	std::atomic<unsigned> integrityChecked;
	std::atomic<unsigned> integrityPassed;
	std::atomic<unsigned> repairAttempted;
	std::atomic<unsigned> repairSaved;
	std::atomic<unsigned> repairRejected;
	std::mutex integrityReportMutex;
	FILE* integrityReport;
	std::wstring integrityReportPath;
	std::mutex recoveryReportMutex;
	FILE* recoveryReport;
	std::wstring recoveryReportPath;
	std::mutex performanceMutex;
	FILE* performanceReport;
	std::wstring performanceReportPath;
	FILE* manifestReport;
	std::wstring manifestReportPath;
	unsigned manifestRowsWritten;
	std::uint64_t manifestInputBytes;
	std::uint64_t manifestSkippedPng;
	std::uint64_t manifestSkippedWebp;
	std::uint64_t manifestSkippedTiff;
	std::uint64_t manifestSkippedRaw;
	std::uint64_t manifestSkippedHeif;
	std::uint64_t manifestSkippedExtra;
	std::mutex pngReportMutex;
	FILE* pngReport;
	std::wstring pngReportPath;
	std::atomic<unsigned> pngChecked;
	std::atomic<unsigned> pngRepaired;
	std::atomic<unsigned> pngExtracted;
	std::atomic<unsigned> apngExtracted;
	std::mutex webpReportMutex;
	FILE* webpReport;
	std::wstring webpReportPath;
	std::atomic<unsigned> webpChecked;
	std::atomic<unsigned> webpExtracted;
	std::atomic<unsigned> webpAnimated;
	std::atomic<unsigned> webpRepaired;
	std::mutex tiffReportMutex;
	FILE* tiffReport;
	std::wstring tiffReportPath;
	std::atomic<unsigned> tiffExtracted;
	std::atomic<unsigned> dngExtracted;
	std::atomic<unsigned> tiffChecked;
	std::atomic<unsigned> tiffRepaired;
	std::mutex rawReportMutex;
	FILE* rawReport;
	std::wstring rawReportPath;
	std::atomic<unsigned> rawExtracted;
	std::atomic<unsigned> rawChecked;
	std::atomic<unsigned> rawRepaired;
	std::mutex heifReportMutex;
	FILE* heifReport;
	std::wstring heifReportPath;
	std::atomic<unsigned> heifExtracted;
	std::atomic<unsigned> heifChecked;
	std::atomic<unsigned> heifRepaired;
	std::mutex extraReportMutex;
	FILE* extraReport;
	std::wstring extraReportPath;
	std::atomic<unsigned> extraExtracted;
	std::atomic<unsigned> extraChecked;
	std::atomic<unsigned> extraRepaired;
    safeexport::ExactContentIndex jpeg2000Index;
    review::Index resources;
    std::atomic<unsigned> webpPartial{0},gifPartial{0},dibCount{0},iconCount{0},resourceDuplicates{0};
    FILE* resourceJournal=nullptr;
    bool resourceJournalFailed=false;
    unsigned pendingResourceRows=0;
    std::mutex resourceJournalMutex;
    std::atomic<std::uint64_t> jpeg2000Duplicates{0};
    std::atomic<unsigned> unverifiedCopies{0};
    std::atomic<unsigned> unverifiedPng{0}, unverifiedWebp{0}, unverifiedBmp{0}, unverifiedGif{0};
    std::atomic<unsigned> salvagedJpeg{0},salvagedPng{0};
    std::mutex auditMutex;
    FILE* jpeg2000Journal = nullptr;
    FILE* issueJournal = nullptr;
    bool jpeg2000JournalFailed = false;
    bool issueJournalFailed = false;
	unsigned startedWorkers;
	unsigned measuredFiles;
	unsigned modernExtracted;
	unsigned legacyExtracted;
	unsigned measuredRepaired;
	double measuredCpuMs;
	double measuredWallMs;
	double modernMs;
	double legacyMs;
	double indexMs;
	double pngMs;
	double webpMs;
	double tiffMs;
	double rawMs;
	double heifMs;
	double extraMs;
	double legacyInitialMs;
	double legacySearchMs;
	double legacyParseMs;
	double legacyExportMs;
	double legacyLogMs;
	std::uint64_t legacySearchCalls;
	std::uint64_t legacyParseCalls;
	std::uint64_t legacySignatureSkipBytes;
	double integrityMs;
	double jpegIntegrityMs;
	double pngIntegrityMs;
	double webpIntegrityMs;
	double tiffIntegrityMs;
	double rawIntegrityMs;
	double heifIntegrityMs;
	double extraIntegrityMs;
	double repairMs;
    RepairTimes repairTimes;
    admission::DecoderMetrics decoderMetrics;

	BatchPool(BatchWorkerContext& owner, BatchCatalog& core)
		: job(owner), validation({owner.observer.context, owner.observer.validation}),
          catalog(core), total(core.Count()),
		  extractJpg(false), extractPng(false), extractApng(false), extractWebp(false),
		  extractTiff(false), extractDng(false),
		  unifiedReport(NULL), unifiedScanned(0), unifiedFallbacks(0),
		  unifiedBypasses(0),
		  next(0), finished(0), failures(0),
		  jpegSizeSkippedModern(0), jpegSizeSkippedLegacy(0),
		  otherSizeSkipped(0), repairedSizeSkipped(0), lastNotice(0), lastStageNotice(0),
		  integrityChecked(0), integrityPassed(0), repairAttempted(0),
		  repairSaved(0), repairRejected(0), integrityReport(NULL),
		  recoveryReport(NULL), performanceReport(NULL), manifestReport(NULL),
		  manifestRowsWritten(0), manifestInputBytes(0),
		  manifestSkippedPng(0), manifestSkippedWebp(0),
		  manifestSkippedTiff(0), manifestSkippedRaw(0),
		  manifestSkippedHeif(0), manifestSkippedExtra(0), pngReport(NULL),
		  pngChecked(0), pngRepaired(0), pngExtracted(0), apngExtracted(0),
		  webpReport(NULL), webpChecked(0), webpExtracted(0),
		  webpAnimated(0), webpRepaired(0), tiffReport(NULL),
		  tiffExtracted(0), dngExtracted(0), tiffChecked(0), tiffRepaired(0),
		  rawReport(NULL), rawExtracted(0), rawChecked(0), rawRepaired(0),
		  heifReport(NULL), heifExtracted(0), heifChecked(0), heifRepaired(0),
		  extraReport(NULL), extraExtracted(0), extraChecked(0), extraRepaired(0),
		  startedWorkers(0),
		  measuredFiles(0), modernExtracted(0), legacyExtracted(0),
		  measuredRepaired(0), measuredCpuMs(0), measuredWallMs(0),
		  modernMs(0), legacyMs(0), indexMs(0), pngMs(0), webpMs(0),
		  tiffMs(0), rawMs(0), heifMs(0), extraMs(0),
		  legacyInitialMs(0), legacySearchMs(0),
		  legacyParseMs(0), legacyExportMs(0), legacyLogMs(0),
		  legacySearchCalls(0), legacyParseCalls(0),
		  legacySignatureSkipBytes(0), integrityMs(0),
		  jpegIntegrityMs(0), pngIntegrityMs(0), webpIntegrityMs(0),
		  tiffIntegrityMs(0), rawIntegrityMs(0), heifIntegrityMs(0),
		  extraIntegrityMs(0), repairMs(0) {}
	~BatchPool() {
        if(videoManifest)std::fclose(videoManifest);
		if (integrityReport) std::fclose(integrityReport);
		if (recoveryReport) std::fclose(recoveryReport);
		if (performanceReport) std::fclose(performanceReport);
		if (manifestReport) std::fclose(manifestReport);
		if (pngReport) std::fclose(pngReport);
		if (webpReport) std::fclose(webpReport);
		if (tiffReport) std::fclose(tiffReport);
		if (rawReport) std::fclose(rawReport);
		if (heifReport) std::fclose(heifReport);
		if (extraReport) std::fclose(extraReport);
        if (resourceJournal) std::fclose(resourceJournal);
			if (jpeg2000Journal) std::fclose(jpeg2000Journal);
			if (issueJournal) std::fclose(issueJournal);
		if (unifiedReport) std::fclose(unifiedReport);
	}
};

std::uint64_t ExportLimitBytes(const BatchPool& pool)
{
	return pool.job.maxExportBytes;
}

std::uint64_t ExportMinBytes(const BatchPool& pool)
{
	return pool.job.minExportBytes;
}

// Index construction reads the input once. Below the adaptive threshold the
// original full scanners are cheaper; above it, one index avoids repeatedly
// reading entire signature-free files across multiple image families.
// A null/failed index always leaves all original full scanners enabled.
bool ShouldBuildSignatureIndex(const BatchPool& pool, std::uint64_t inputBytes)
{
	const unsigned selectedFamilies =
		(pool.extractJpg ? 1u : 0u) +
		(pool.extractPng || pool.extractApng ? 1u : 0u) +
		(pool.extractWebp ? 1u : 0u) +
		(pool.extractTiff || pool.extractDng ? 1u : 0u) +
		(!pool.rawFormats.empty() ? 1u : 0u) +
		(!pool.heifFormats.empty() ? 1u : 0u) +
		(!pool.extraFormats.empty() ? 1u : 0u);
	if (selectedFamilies < 2) return false;
	const std::uint64_t minimumBytes = selectedFamilies >= 4 ?
		512ULL * 1024 : selectedFamilies >= 3 ?
		1024ULL * 1024 : 8ULL * 1024 * 1024;
	return inputBytes >= minimumBytes;
}



std::string QuoteCsv(const std::string& value)
{
	std::string result = "\"";
	for (std::size_t i = 0; i < value.size(); ++i) {
		if (value[i] == '"') result += "\"\"";
		else if (value[i] == '\r' || value[i] == '\n') result += ' ';
		else result += value[i];
	}
	return result + '"';
}

// Per-file timing is deliberately independent of the worker's GUI progress.
// Wall-clock stages are *inclusive*, and a batch sum across parallel workers
// may exceed actual batch wall time. CPU time is Windows user+kernel thread
// time, not estimated from AVX2 instruction counts or wall-clock duration.
struct BatchPerformance
{
	std::wstring file;
	std::wstring errorDetail;
	std::string indexMode = "DIRECT_SCAN";
	unsigned index = 0;
	std::uint32_t threadId = 0;
	std::uint64_t inputBytes = 0;
	std::uint64_t modernBytes = 0;
	std::uint64_t candidates = 0;
	std::uint64_t rejected = 0;
	unsigned modernFiles = 0;
	unsigned legacyFiles = 0;
	unsigned pngFiles = 0;
	unsigned apngFiles = 0;
	unsigned webpFiles = 0;
	unsigned tiffFiles = 0;
	unsigned dngFiles = 0;
	unsigned rawFiles = 0;
	unsigned heifFiles = 0;
	unsigned extraFiles = 0;
	unsigned recoveredCopies = 0;
	std::uint64_t skippedModern = 0;
	std::uint64_t skippedLegacy = 0;
	std::uint64_t skippedPng = 0;
	std::uint64_t skippedWebp = 0;
	std::uint64_t skippedTiff = 0;
	std::uint64_t skippedRaw = 0;
	std::uint64_t skippedHeif = 0;
	std::uint64_t skippedExtra = 0;
	std::uint64_t skippedRepair = 0;
	unsigned checked = 0;
	unsigned repaired = 0;
	bool avx2 = false;
	bool legacyIdctAvx2 = false;
	std::string status = "OK";
	double modernMs = 0;
	double indexMs = 0;
	double pngMs = 0;
	double webpMs = 0;
	double tiffMs = 0;
	double rawMs = 0;
	double heifMs = 0;
	double extraMs = 0;
	double modernReadMs = 0;
	double modernScanMs = 0;
	double modernParseMs = 0;
	double modernCopyMs = 0;
	double legacyMs = 0;
	double legacyInitialMs = 0;
	double legacySearchMs = 0;
	double legacyParseMs = 0;
	double legacyExportMs = 0;
	double legacyLogMs = 0;
	std::uint64_t legacySearchCalls = 0;
	std::uint64_t legacyParseCalls = 0;
	std::uint64_t legacySignatureSkipBytes = 0;
	double integrityMs = 0;
	double jpegIntegrityMs = 0;
	double pngIntegrityMs = 0;
	double webpIntegrityMs = 0;
	double tiffIntegrityMs = 0;
	double rawIntegrityMs = 0;
	double heifIntegrityMs = 0;
	double extraIntegrityMs = 0;
	double structureMs = 0;
	double wicMs = 0;
	double repairMs = 0;
    RepairTimes repairTimes;
    admission::DecoderMetrics decoderMetrics;
	double repairWriteMs = 0;
	double cpuMs = 0;
	double wallMs = 0;
};

double CurrentThreadCpuMilliseconds()
{
#if defined(_WIN32)
	FILETIME created = {}, exited = {}, kernel = {}, user = {};
	if (!::GetThreadTimes(::GetCurrentThread(), &created, &exited, &kernel, &user))
		return -1.0;
	ULARGE_INTEGER k = {}, u = {};
	k.LowPart = kernel.dwLowDateTime; k.HighPart = kernel.dwHighDateTime;
	u.LowPart = user.dwLowDateTime; u.HighPart = user.dwHighDateTime;
	return static_cast<double>(k.QuadPart + u.QuadPart) / 10000.0;

#else
    return -1.0; // Windows product thread accounting is unavailable here.
#endif
}

void MarkBatchFileError(BatchPerformance& perf, const std::wstring& stage,
	const std::wstring& detail)
{
	perf.status = "ERROR";
	if (!perf.errorDetail.empty()) perf.errorDetail += L" | ";
	perf.errorDetail += stage;
	if (!detail.empty()) perf.errorDetail += L": " + detail;
}

std::string TsvField(const std::wstring& value)
{
    std::string text = ToUtf8(value), result;
    for (char c : text) {
        if (c == '\t') result += "\\t";
        else if (c == '\r') result += "\\r";
        else if (c == '\n') result += "\\n";
        else if (c == '\\') result += "\\\\";
        else result += c;
    }
    return result;
}

FILE* OpenBatchJournal(const std::wstring& directory, const wchar_t* leaf,
    const char* header)
{
    const std::wstring wanted = forensic::TextPointer(directory + L"\\" + leaf);
    BuildBatchDirectoryPath(Wide(wanted.c_str()));
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        const std::wstring name = safeexport::detail::CandidateName(wanted, attempt);
        int error = 0;
        safeexport::detail::File file = safeexport::detail::OpenNew(name, error);
        if (file) {
            if (std::fputs(header, file.get()) < 0 || std::fflush(file.get())) return nullptr;
            return file.release();
        }
        if (error != EEXIST) break;
    }
    return nullptr;
}

void RecordBatchIssue(BatchPool& pool, const std::wstring& source,
    const std::wstring& status, const std::wstring& detail)
{
    std::lock_guard<std::mutex> guard(pool.auditMutex);
    if (pool.issueJournalFailed) return;
    if (!pool.issueJournal) pool.issueJournal = OpenBatchJournal(pool.job.extractDirectory,
        L"recovery_issues.tsv", "source_file\tstatus\tdetail\r\n");
    if (!pool.issueJournal) {
        pool.issueJournalFailed = true; ++pool.failures;
        PostBatchProgress(pool.job.observer, pool.finished.load(), pool.total,
            L"Cannot create recovery_issues.tsv; recovery continues, see Batch errors.", false, true);
        return;
    }
    const std::string row = TsvField(source) + "\t" + TsvField(status) + "\t" +
        TsvField(detail) + "\r\n";
    if (std::fwrite(row.data(), 1, row.size(), pool.issueJournal) != row.size() ||
        std::fflush(pool.issueJournal)) { pool.issueJournalFailed = true; ++pool.failures; }
}

bool RecordVideoPart(BatchPool& pool,const std::wstring& source,const modernvideo::Recovered& r)
{
    std::lock_guard<std::mutex> lock(pool.videoMutex);
    if(pool.videoManifestFailed)return false;
    if(!pool.videoManifest)pool.videoManifest=OpenBatchJournal(pool.job.extractDirectory+L"\\VIDEO",
        L"video_parts.tsv", "source_file\tsource_offset\tstream_bytes\tformat\tcodecs\tstructure\tgroup\tpart\tparts\tpart_offset\tbytes\toutput_path\tdecision\r\n");
    if(!pool.videoManifest){pool.videoManifestFailed=true;return false;}
    const auto& i=r.inspection;
    const std::string row=TsvField(source)+"\t"+std::to_string(i.sourceOffset)+"\t"+std::to_string(i.bytes)+"\t"+
        i.format+"\t"+modernvideo::CodecNames(i.codecs)+"\t"+
        (i.complete?"STRUCTURE_COMPLETE":i.elementary?"ELEMENTARY_FRAGMENT":"CONTAINER_FRAGMENT")+"\t"+
        std::to_string(r.group)+"\t"+std::to_string(r.part)+"\t"+std::to_string(r.parts)+"\t"+
        std::to_string(r.partOffset)+"\t"+std::to_string(r.bytes)+"\t"+TsvField(Wide(r.path.c_str()))+"\t"+
        (r.reused?"EXACT_DUPLICATE_REUSED":"SAVED")+"\r\n";
    if(std::fwrite(row.data(),1,row.size(),pool.videoManifest)!=row.size() || std::fflush(pool.videoManifest)) {
        pool.videoManifestFailed=true;return false;
    }
    return true;
}

void RecordResource(BatchPool& pool,const std::wstring& source,std::uint64_t offset,
                    const review::Result& result) {
    const auto row=TsvField(source)+"\t"+std::to_string(offset)+"\t"+std::to_string(result.sourceBytes)+
        (result.icon ? "\tICO\t" : "\tBMP\t")+TsvField(result.path)+
        (result.state==review::State::reused ? "\tEXACT_DUPLICATE_REUSED\r\n" : "\tSAVED\r\n");
    std::lock_guard<std::mutex> guard(pool.resourceJournalMutex);
    if (pool.resourceJournalFailed) return;
    if (!pool.resourceJournal) pool.resourceJournal=OpenBatchJournal(pool.job.extractDirectory+L"\\!repair",
        L"dib_occurrences.tsv","source_file\tsource_offset\tsource_bytes\ttype\toutput_path\tdecision\r\n");
    if (!pool.resourceJournal || std::fwrite(row.data(),1,row.size(),pool.resourceJournal)!=row.size() ||
        (++pool.pendingResourceRows==32 && std::fflush(pool.resourceJournal))) {
        pool.resourceJournalFailed=true;
        ++pool.failures;
    }
    if (pool.pendingResourceRows==32) pool.pendingResourceRows=0;
}

void RecordJpeg2000Occurrence(BatchPool& pool, const std::wstring& source,
    std::uint64_t offset, std::uint64_t bytes, const std::wstring& output, bool reused)
{
    std::lock_guard<std::mutex> guard(pool.auditMutex);
    if (pool.jpeg2000JournalFailed) return;
    if (!pool.jpeg2000Journal) pool.jpeg2000Journal = OpenBatchJournal(pool.job.extractDirectory,
        L"jpeg2000_occurrences.tsv", "source_file\tsource_offset\tbytes\toutput_path\tdecision\r\n");
    if (!pool.jpeg2000Journal) {
        pool.jpeg2000JournalFailed = true; ++pool.failures;
        PostBatchProgress(pool.job.observer, pool.finished.load(), pool.total,
            L"Cannot create JPEG 2000 occurrence journal; image recovery continues.", false, true);
        return;
    }
    const std::string row = TsvField(Wide(source.c_str())) + "\t" + std::to_string(offset) +
        "\t" + std::to_string(bytes) + "\t" + TsvField(Wide(output.c_str())) + "\t" +
        (reused ? "EXACT_DUPLICATE_REUSED" : "SAVED") + "\r\n";
    if (std::fwrite(row.data(), 1, row.size(), pool.jpeg2000Journal) != row.size() ||
        std::fflush(pool.jpeg2000Journal)) { pool.jpeg2000JournalFailed = true; ++pool.failures; }
}

void SeedJpeg2000Index(BatchPool& pool)
{
    pool.jpeg2000Index.SetObserver([&pool](const std::wstring& source, std::uint64_t offset,
        std::uint64_t bytes, const std::wstring& output, bool reused) {
        try { RecordJpeg2000Occurrence(pool, source, offset, bytes, output, reused); }
        catch (...) { ++pool.failures; } // A journal failure never suppresses image outputs.
    });
    if (pool.job.repairExisting) return;
#if defined(_WIN32)
    for (const wchar_t* format : {L"JP2", L"J2K"}) {
        const std::string code = format[1] == L'P' ? "JP2" : "J2K";
        if (std::find(pool.extraFormats.begin(), pool.extraFormats.end(), code) ==
            pool.extraFormats.end()) continue;
        const std::wstring directory = pool.job.extractDirectory + L"\\" + format;
        const std::wstring mask = directory + L"\\*." + format;
        WIN32_FIND_DATAW found = {};
        HANDLE search = ::FindFirstFileW(mask.c_str(), &found);
        if (search == INVALID_HANDLE_VALUE) continue;
        do {
            if (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
            const std::wstring path = forensic::TextPointer(directory + L"\\" + found.cFileName);
            // Unreadable old outputs never cause candidates to be discarded.
            // They simply cannot serve as an exact-duplicate match.
            pool.jpeg2000Index.AddExisting(path);
        } while (::FindNextFileW(search, &found));
        ::FindClose(search);
    }
#endif
}

inline void SetRecoveryError(std::string& target, const std::wstring& value) { target = ToUtf8(value); }
inline void SetRecoveryError(std::wstring& target, const std::wstring& value) {
    target.assign(forensic::TextPointer(value), value.size());
}

template<class Action, class Error>
bool TryRecoveryCall(const Action& action, Error& error)
{
    try { return action(); }
     catch (const std::exception& ex) { SetRecoveryError(error, Wide(ex.what())); }
    catch (...) { SetRecoveryError(error, Wide(L"Unexpected recovery error")); }
    return false;
}

template<class Action>
void ContinueRecoveryStage(BatchPool& pool, BatchPerformance& perf,
    const std::wstring& stage, const Action& action)
{
    std::string error;
    if (!TryRecoveryCall([&]() { action(); return true; }, error)) {
        MarkBatchFileError(perf, stage, Wide(error.c_str())); ++pool.failures;
    }
}

void RecordBatchPerformance(BatchPool& pool, const BatchPerformance& perf)
{
	std::lock_guard<std::mutex> guard(pool.performanceMutex);
    if (perf.status != "OK" || !perf.errorDetail.empty()) {
        RecordBatchIssue(pool, perf.file, Wide(perf.status.c_str()), perf.errorDetail);
        if (perf.status == "ERROR" || perf.status == "MISSING")
            PostBatchProgress(pool.job.observer, pool.finished.load(), pool.total,
                perf.file + L": " + perf.errorDetail, false, true);
    }
	++pool.measuredFiles;
	pool.modernExtracted += perf.modernFiles;
	pool.legacyExtracted += perf.legacyFiles;
	pool.measuredRepaired += perf.repaired;
	if (perf.cpuMs >= 0) pool.measuredCpuMs += perf.cpuMs;
	pool.measuredWallMs += perf.wallMs;
	pool.modernMs += perf.modernMs;
	pool.legacyMs += perf.legacyMs;
	pool.indexMs += perf.indexMs;
	pool.pngMs += perf.pngMs;
	pool.webpMs += perf.webpMs;
	pool.tiffMs += perf.tiffMs;
	pool.rawMs += perf.rawMs;
	pool.heifMs += perf.heifMs;
	pool.extraMs += perf.extraMs;
	pool.legacyInitialMs += perf.legacyInitialMs;
	pool.legacySearchMs += perf.legacySearchMs;
	pool.legacyParseMs += perf.legacyParseMs;
	pool.legacyExportMs += perf.legacyExportMs;
	pool.legacyLogMs += perf.legacyLogMs;
	pool.legacySearchCalls += perf.legacySearchCalls;
	pool.legacyParseCalls += perf.legacyParseCalls;
	pool.legacySignatureSkipBytes += perf.legacySignatureSkipBytes;
	pool.integrityMs += perf.integrityMs;
	pool.jpegIntegrityMs += perf.jpegIntegrityMs;
	pool.pngIntegrityMs += perf.pngIntegrityMs;
	pool.webpIntegrityMs += perf.webpIntegrityMs;
	pool.tiffIntegrityMs += perf.tiffIntegrityMs;
	pool.rawIntegrityMs += perf.rawIntegrityMs;
	pool.heifIntegrityMs += perf.heifIntegrityMs;
	pool.extraIntegrityMs += perf.extraIntegrityMs;
	pool.repairMs += perf.repairMs;
    pool.repairTimes.Add(perf.repairTimes);
    pool.decoderMetrics.grants+=perf.decoderMetrics.grants;
    pool.decoderMetrics.exclusive+=perf.decoderMetrics.exclusive;
    pool.decoderMetrics.exclusiveWaitNs+=perf.decoderMetrics.exclusiveWaitNs;
    pool.decoderMetrics.waits+=perf.decoderMetrics.waits;
    pool.decoderMetrics.waitNs+=perf.decoderMetrics.waitNs;
    pool.decoderMetrics.profileReads+=perf.decoderMetrics.profileReads;
    pool.decoderMetrics.profileBytes+=perf.decoderMetrics.profileBytes;
    pool.decoderMetrics.jpegLargeReuses+=perf.decoderMetrics.jpegLargeReuses;
    pool.decoderMetrics.jpegReusedBytes+=perf.decoderMetrics.jpegReusedBytes;
    pool.decoderMetrics.jpegCompareMisses+=perf.decoderMetrics.jpegCompareMisses;
    pool.decoderMetrics.jpegDecodes+=perf.decoderMetrics.jpegDecodes;
    pool.decoderMetrics.jpegReuses+=perf.decoderMetrics.jpegReuses;
    pool.decoderMetrics.jpegWaitNs+=perf.decoderMetrics.jpegWaitNs;
    pool.decoderMetrics.pngWaitNs+=perf.decoderMetrics.pngWaitNs;
    pool.decoderMetrics.webpWaitNs+=perf.decoderMetrics.webpWaitNs;
    pool.decoderMetrics.resourceWaitNs+=perf.decoderMetrics.resourceWaitNs;
	pool.manifestInputBytes += perf.inputBytes;
	pool.manifestSkippedPng += perf.skippedPng;
	pool.manifestSkippedWebp += perf.skippedWebp;
	pool.manifestSkippedTiff += perf.skippedTiff;
	pool.manifestSkippedRaw += perf.skippedRaw;
	pool.manifestSkippedHeif += perf.skippedHeif;
	pool.manifestSkippedExtra += perf.skippedExtra;
	// One compact manifest per batch, one row per input. It replaces the
	// millions of optional per-format TXT/CSV diagnostic files, not the
	// required JPEG *_report.txt files.
	if (pool.manifestReport) {
		const std::string row = QuoteCsv(ToUtf8(perf.file)) + "," +
			QuoteCsv(perf.status) + "," + QuoteCsv(ToUtf8(perf.errorDetail)) + "," +
			std::to_string(perf.inputBytes) + "," +
			std::to_string(perf.modernFiles) + "," +
			std::to_string(perf.legacyFiles) + "," +
			std::to_string(perf.pngFiles) + "," +
			std::to_string(perf.apngFiles) + "," +
			std::to_string(perf.webpFiles) + "," +
			std::to_string(perf.tiffFiles) + "," +
			std::to_string(perf.dngFiles) + "," +
			std::to_string(perf.rawFiles) + "," +
			std::to_string(perf.heifFiles) + "," +
			std::to_string(perf.extraFiles) + "," +
			std::to_string(perf.recoveredCopies) + "," +
			std::to_string(perf.skippedModern) + "," +
			std::to_string(perf.skippedLegacy) + "," +
			std::to_string(perf.skippedPng) + "," +
			std::to_string(perf.skippedWebp) + "," +
			std::to_string(perf.skippedTiff) + "," +
			std::to_string(perf.skippedRaw) + "," +
			std::to_string(perf.skippedHeif) + "," +
			std::to_string(perf.skippedExtra) + "," +
			std::to_string(perf.skippedRepair) + "," +
			std::to_string(perf.wallMs) + "," +
			QuoteCsv(perf.indexMode) + "," +
			std::to_string(perf.indexMs) + "," +
			std::to_string(perf.modernMs) + "," +
			std::to_string(perf.legacyMs) + "," +
			std::to_string(perf.pngMs) + "," +
			std::to_string(perf.webpMs) + "," +
			std::to_string(perf.tiffMs) + "," +
			std::to_string(perf.rawMs) + "," +
			std::to_string(perf.heifMs) + "," +
			std::to_string(perf.extraMs) + "," +
			std::to_string(perf.integrityMs) + "," +
			std::to_string(perf.repairMs) + "," +
			std::to_string(perf.jpegIntegrityMs) + "," +
			std::to_string(perf.pngIntegrityMs) + "," +
			std::to_string(perf.webpIntegrityMs) + "," +
			std::to_string(perf.tiffIntegrityMs) + "," +
			std::to_string(perf.rawIntegrityMs) + "," +
			std::to_string(perf.heifIntegrityMs) + "," +
			std::to_string(perf.extraIntegrityMs) + "," +
			std::to_string(perf.legacyInitialMs) + "," +
			std::to_string(perf.legacySearchMs) + "," +
			std::to_string(perf.legacyParseMs) + "," +
			std::to_string(perf.legacyExportMs) + "," +
			std::to_string(perf.legacyLogMs) + "," +
			std::to_string(perf.legacySearchCalls) + "," +
			std::to_string(perf.legacyParseCalls) + "," +
			std::to_string(perf.legacySignatureSkipBytes) + "\r\n";
		if (std::fwrite(row.data(), 1, row.size(), pool.manifestReport) != row.size() ||
			(++pool.manifestRowsWritten % 128 == 0 &&
			std::fflush(pool.manifestReport) != 0)) ++pool.failures;
	}
	if (!pool.performanceReport) return;
	std::string row = QuoteCsv(ToUtf8(perf.file)) + "," +
		std::to_string(perf.index) + "," + QuoteCsv(perf.status) + "," +
		std::to_string(perf.threadId) + "," +
		std::to_string(perf.inputBytes) + "," +
		std::to_string(perf.modernFiles) + "," +
		std::to_string(perf.legacyFiles) + "," +
		std::to_string(perf.modernBytes) + "," +
		std::to_string(perf.candidates) + "," +
		std::to_string(perf.rejected) + "," +
		std::to_string(perf.checked) + "," +
		std::to_string(perf.repaired) + "," +
		(perf.avx2 ? "1" : "0") + "," +
		std::to_string(perf.modernMs) + "," +
		std::to_string(perf.modernReadMs) + "," +
		std::to_string(perf.modernScanMs) + "," +
		std::to_string(perf.modernParseMs) + "," +
		std::to_string(perf.modernCopyMs) + "," +
		std::to_string(perf.legacyMs) + "," +
		std::to_string(perf.integrityMs) + "," +
		std::to_string(perf.structureMs) + "," +
		std::to_string(perf.wicMs) + "," +
		std::to_string(perf.repairMs) + "," +
		std::to_string(perf.repairWriteMs) + "," +
		std::to_string(perf.cpuMs) + "," +
		std::to_string(perf.wallMs) + "," +
		(perf.legacyIdctAvx2 ? "1" : "0") + "," +
		std::to_string(perf.legacyInitialMs) + "," +
		std::to_string(perf.legacySearchMs) + "," +
		std::to_string(perf.legacyParseMs) + "," +
		std::to_string(perf.legacyExportMs) + "," +
		std::to_string(perf.legacyLogMs) + "," +
		std::to_string(perf.legacySearchCalls) + "," +
		std::to_string(perf.legacyParseCalls) + "," +
		std::to_string(perf.legacySignatureSkipBytes) + "\r\n";
	if (std::fwrite(row.data(), 1, row.size(), pool.performanceReport) != row.size())
		++pool.failures;
}

struct BatchPerformanceScope
{
	BatchPool& pool;
	BatchPerformance perf;
    admission::DecoderMetrics* priorMetrics=admission::activeMetrics;
	modernjpeg::PerfClock::time_point start;
	double cpuStart;

	BatchPerformanceScope(BatchPool& owner, unsigned index, const std::wstring& filename)
		: pool(owner), start(modernjpeg::PerfClock::now()),
		  cpuStart(CurrentThreadCpuMilliseconds())
	{
		perf.file = filename;
		perf.index = index;
		perf.threadId = ThreadIdentifier();
        admission::activeMetrics=&perf.decoderMetrics;
	}
	~BatchPerformanceScope()
	{
        admission::activeMetrics=priorMetrics;
		perf.wallMs = modernjpeg::ElapsedMilliseconds(start);
		const double cpuEnd = CurrentThreadCpuMilliseconds();
		perf.cpuMs = cpuStart < 0 || cpuEnd < 0 ? -1.0 :
			(cpuEnd >= cpuStart ? cpuEnd - cpuStart : 0.0);
		try { RecordBatchPerformance(pool, perf); }
		catch (...) { ++pool.failures; } // Measurement must never interrupt extraction.
	}
};

void ObserveValidationCall(BatchPool& pool, ValidationCallPhase phase,
    ValidationRoute route, VerifierPath verifier, std::wstring_view path,
    std::string_view status, std::string_view backend = {},
    const NativeValidation* native = nullptr) noexcept {
    const auto& observer = pool.job.observer;
    if (observer.validationCall)
        observer.validationCall(observer.context, {phase, route, verifier, path, status, backend, native});
}
void ObserveServiceCall(BatchPool& pool, const std::wstring& path,
    const ImageVerification& result) noexcept {
    ObserveValidationCall(pool, ValidationCallPhase::primary, result.route,
        result.SelectedVerifier(), path, result.status, {}, &result.native);
}
modernjpeg::IntegrityResult CheckRecoveredJpeg(BatchPool& pool,
	const std::wstring& source, const std::wstring& recovered, admission::JpegMemo& sameInput)
{
	modernjpeg::IntegrityResult result;
	modernjpeg::AnalyzeIntegrity(forensic::TextPointer(recovered), result, &sameInput);
    ObserveValidationCall(pool, ValidationCallPhase::primary, ValidationRoute::jpeg,
        VerifierPath::original_jpeg, recovered, result.verdict, result.decoder);
	++pool.integrityChecked;
	if (result.verdict == "DECODE_OK") ++pool.integrityPassed;
	if (!pool.integrityReport) return result;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(recovered)) + "," + QuoteCsv(result.verdict) + "," +
		QuoteCsv(result.decoder) + "," + std::to_string(result.width) + "," +
		std::to_string(result.height) + "," + std::to_string(result.bytes) + "," +
		std::to_string(result.markerSegments) + "," + std::to_string(result.scans) + "," +
		std::to_string(result.restartMarkers) + "," +
		std::to_string(result.quantizationTables) + "," +
		std::to_string(result.huffmanTables) + "," +
		std::to_string(result.decodedRows) + "," +
		(result.errorOffset == UINT64_MAX ? std::string() : std::to_string(result.errorOffset)) +
		"," + QuoteCsv(result.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.integrityReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.integrityReport) != row.size())
		++pool.failures;
	return result;
}

void RecordRepair(BatchPool& pool, const std::wstring& source,
	const modernjpeg::RepairResult& result)
{
	++pool.repairAttempted;
	if (result.status == "REPAIRED") ++pool.repairSaved;
    if (result.status == "SALVAGED") ++pool.salvagedJpeg;
    if (result.status == "UNVERIFIED") {
        if (result.outputPath.empty()) ++pool.repairRejected;
        else ++pool.unverifiedCopies;
    }
	if (!pool.recoveryReport) return;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(result.status) + "," + QuoteCsv(result.method) + "," +
		QuoteCsv(result.before.verdict) + "," + QuoteCsv(result.before.decoder) + "," +
		QuoteCsv(result.after.verdict) + "," + QuoteCsv(result.after.decoder) + "," +
		QuoteCsv(ToUtf8(Wide(result.outputPath.c_str()))) + "," +
		std::to_string(result.before.width) + "," +
		std::to_string(result.before.height) + "," +
		std::to_string(result.before.bytes) + "," +
		QuoteCsv(result.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.recoveryReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.recoveryReport) != row.size())
		++pool.failures;
}

// Independent PNG/APNG integrity and repair reporting. JPEG's existing
// recovery/integrity CSV format and behavior are not modified.
// Every integrity decode contributes to the existing total AND its own
// format column in the one-file Batch manifest. These are elapsed timings
// summed across workers, not additional work and not global wall time.
struct ScopedBatchStage
{
	double& total;
	double& family;
	modernjpeg::PerfClock::time_point start;
    admission::Size* wait;
    admission::Size before;
    ScopedBatchStage(double& totalMs, double& familyMs, admission::Size* familyWait=nullptr)
        : total(totalMs), family(familyMs), start(modernjpeg::PerfClock::now()),
          wait(familyWait), before(wait && admission::activeMetrics ? admission::activeMetrics->waitNs : 0) {}
	~ScopedBatchStage() {
		const double duration = modernjpeg::ElapsedMilliseconds(start);
		total += duration;
		family += duration;
        if (wait && admission::activeMetrics) *wait+=admission::activeMetrics->waitNs-before;
	}
	ScopedBatchStage(const ScopedBatchStage&) = delete;
	ScopedBatchStage& operator=(const ScopedBatchStage&) = delete;
};

void RecordPng(BatchPool& pool, const std::wstring& source,
	const modernpng::Recovered& image, const std::string& decode,
	const modernpng::RepairResult& repair)
{
	if (!pool.pngReport) return;
	const modernpng::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		(info.animated ? "APNG" : "PNG") + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.chunks) + "," +
		std::to_string(info.frames) + "," + std::to_string(info.crcErrors) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.pngReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.pngReport) != row.size())
		++pool.failures;
}

void InspectAndRepairPng(BatchPool& pool,
	const std::wstring& source, const modernpng::Recovered& image,
	BatchPerformance& perf, admission::RasterMemo& repeated, std::wstring& previousOutput)
{
	++pool.pngChecked;
	std::string decodeDetail;
	bool decoded = false;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.pngIntegrityMs, &perf.decoderMetrics.pngWaitNs);
		const auto verified = pool.validation.Verify(image.path, PngRoute(image.inspection.animated), [&] {
            return modernpng::VerifyDefaultImage(image.path, image.inspection.width,
                image.inspection.height, decodeDetail, &repeated) ? "DECODE_OK" : "DECODE_FAILED";
        }, image.inspection.width, image.inspection.height, {}, &repeated);
        ObserveServiceCall(pool, image.path, verified);
        decoded = verified.status == "DECODE_OK";
        if (!verified.usedFallback) decodeDetail = "Native PNG/APNG complete visual content decoded";
	}
	modernpng::RepairResult repair;
	if (!image.inspection.complete || image.inspection.crcErrors) {
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\%s\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory), image.inspection.animated ? L"APNG" : L"PNG",
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.png, &perf.decoderMetrics.pngWaitNs);
			if (!modernpng::AttemptRepair(image, forensic::TextPointer(stem), repair,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification,
                RepairDestination, &previousOutput)) {
				MarkBatchFileError(perf, L"PNG repair", Wide(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED") {
			++pool.pngRepaired; ++perf.recoveredCopies;
		}
        perf.repairTimes.stagePng+=repair.stageMs;
        perf.repairTimes.verifyPng+=repair.verifyMs;
        perf.repairTimes.publishPng+=repair.publishMs;
        if (repair.status=="SALVAGED") ++pool.salvagedPng;
        if (repair.status=="UNVERIFIED" && !repair.outputPath.empty()) ++pool.unverifiedPng;
	}
	if (!decoded && repair.status == "NO_CHANGE")
		repair.detail = "Default image decoder rejected this PNG; no safe automatic fix";
	RecordPng(pool, source, image, decodeDetail, repair);
    if (!repair.outputPath.empty()) previousOutput.swap(repair.outputPath);
}

// WebP's RIFF container has no CRC field. Decode results and conservative
// RIFF-size repairs use a separate CSV and never alter existing JPEG/PNG logs.
template<class Repair>
void TrackPartial(BatchPool& pool,BatchPerformance& perf,const review::Result& result,
                  Repair& repair,bool webp) {
    if (result.state==review::State::ioError) {
        MarkBatchFileError(perf,L"Review copy",L"Read, verification or publication error");
        ++pool.failures;
    } else if (result.state==review::State::outside) {
        ++pool.repairedSizeSkipped;
        ++perf.skippedRepair;
        if (repair.outputPath.empty()) repair.status="SKIPPED_SIZE_LIMIT";
        else repair.detail+=". Additional partial copy outside export range";
    } else if (result.state==review::State::saved) {
        repair.status="SALVAGED";
        repair.method=webp ? "CORRECT_MISSING_VP8X_METADATA" : "KEEP_COMPLETE_GIF_PREFIX";
        repair.detail="Partial copy with "+std::to_string(result.frames)+" fully decoded frames";
        // Both variants are evidence. Keep one report row per source.
        if (!repair.outputPath.empty())
            repair.detail+=". Separate UNVERIFIED copy: "+ToUtf8(repair.outputPath);
        repair.outputPath=result.path;
        ++(webp ? pool.webpPartial : pool.gifPartial);
    }
}

void RecordWebp(BatchPool& pool, const std::wstring& source,
	const modernwebp::Recovered& image, const std::string& decode,
	const modernwebp::RepairResult& repair)
{
	if (!pool.webpReport) return;
	const modernwebp::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		(info.animated ? "ANIMATED_WEBP" : "WEBP") + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.chunks) + "," +
		std::to_string(info.frames) + "," +
		std::to_string(info.declaredRiffSize) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.webpReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.webpReport) != row.size())
		++pool.failures;
}

void InspectAndRepairWebp(BatchPool& pool,
	const std::wstring& source, const modernwebp::Recovered& image,
	BatchPerformance& perf, admission::RasterMemo& repeated)
{
	++pool.webpChecked;
	std::string decoded;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.webpIntegrityMs, &perf.decoderMetrics.webpWaitNs);
        auto verified = pool.validation.Verify(image.path, ValidationRoute::webp, [&] {
            return modernwebp::VerifyImage(image.path, image.inspection.width,
                image.inspection.height, image.inspection.animated, image.inspection.frames, &repeated);
        }, image.inspection.width, image.inspection.height,
            WebpExpectation{image.inspection.animated, image.inspection.frames}, &repeated);
        ObserveServiceCall(pool, image.path, verified);
        decoded = std::move(verified.status);
	}
	modernwebp::RepairResult repair;
	if (image.inspection.riffLengthMismatch && image.inspection.containerOk) {
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\WEBP\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory),
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.webp, &perf.decoderMetrics.webpWaitNs);
			if (!modernwebp::AttemptRepair(image, forensic::TextPointer(stem), repair,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification,
                ImageValidation::VerifyWebpCandidate, RepairDestination)) {
				MarkBatchFileError(perf, L"WebP repair", Wide(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.webpRepaired; ++perf.recoveredCopies;
		}
	}
    if (repair.status=="UNVERIFIED" && !repair.outputPath.empty()) ++pool.unverifiedWebp;
    if (decoded!="DECODE_OK" && (repair.status=="UNVERIFIED" || repair.status=="NO_CHANGE") &&
        image.inspection.containerOk) {
        ScopedBatchStage timer(perf.repairMs,perf.repairTimes.webp, &perf.decoderMetrics.webpWaitNs);
        const auto path=pool.job.extractDirectory+L"\\!repair\\WEBP\\02_partial\\unknown\\"+
            PathFileName(image.path)+L".recovered.export.flags.webp";
        TrackPartial(pool,perf,review::Webp(image,path,{ExportMinBytes(pool),ExportLimitBytes(pool)}),repair,true);
    }
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"WebP codec unavailable; RIFF/frame structural checks performed" :
			(decoded == "DECODE_SKIPPED_SIZE" ?
			"Image exceeds safe decode allocation cap; original preserved" :
			"Image decode failed; compressed pixel data preserved without alteration");
	RecordWebp(pool, source, image, decoded, repair);
}

// TIFF, BigTIFF and DNG are scanned by an independent IFD-aware module.
// The JPEG, PNG and WebP integrity and recovery paths are intentionally intact.
void RecordTiffDng(BatchPool& pool, const std::wstring& source,
	const moderntiff::Recovered& image, const std::string& decoded,
	const moderntiff::RepairResult& repair)
{
	if (!pool.tiffReport) return;
	const moderntiff::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		(info.dng ? "DNG" : (info.bigTiff ? "BIGTIFF" : "TIFF")) + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decoded) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.ifds) + "," +
		std::to_string(info.segments) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.tiffReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.tiffReport) != row.size())
		++pool.failures;
}

void InspectAndRepairTiffDng(BatchPool& pool,
	const std::wstring& source, const moderntiff::Recovered& image,
	BatchPerformance& perf, admission::RasterMemo& repeated)
{
	++pool.tiffChecked;
	std::string decoded;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.tiffIntegrityMs);
        auto verified = pool.validation.Verify(image.path,
            TiffRoute(image.inspection.dng), [&] {
                return moderntiff::VerifyImage(image.path, image.inspection.width, image.inspection.height, image.inspection.dng, &repeated);
            }, image.inspection.width, image.inspection.height, {}, &repeated);
        ObserveServiceCall(pool, image.path, verified);
        decoded = std::move(verified.status);
	}
	moderntiff::RepairResult repair;
	if (image.inspection.invalidNextIfd) {
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\%s\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory),
			image.inspection.dng ? L"DNG" : L"TIFF",
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.tiff);
			if (!moderntiff::AttemptRepair(image, forensic::TextPointer(stem), repair,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification,
                ImageValidation::VerifyTiffCandidate) || !GroupClosedRepair(repair)) {
				MarkBatchFileError(perf, L"TIFF/DNG repair", Wide(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.tiffRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No Windows codec; TIFF/DNG directory and image-span checks completed" :
			"Pixel decode not verified; original preserved; no safe automatic fix";
	RecordTiffDng(pool, source, image, decoded, repair);
}

// Camera RAW is independent of all earlier JPEG/PNG/WebP/TIFF/DNG modules.
// The original RAW mosaic is never modified, even when no Windows codec exists.
void RecordCameraRaw(BatchPool& pool, const std::wstring& source,
	const modernraw::Recovered& image, const std::string& decode,
	const modernraw::RepairResult& repair)
{
	if (!pool.rawReport) return;
	const modernraw::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.verdict) + "," +
		QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.ifds) + "," +
		std::to_string(info.segments) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.rawReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.rawReport) != row.size())
		++pool.failures;
}

void InspectAndRepairCameraRaw(BatchPool& pool,
	const std::wstring& source, const modernraw::Recovered& image,
	BatchPerformance& perf)
{
	++pool.rawChecked;
	std::string decoded;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.rawIntegrityMs);
		decoded = modernraw::VerifyImage(image.path,
			image.inspection.width, image.inspection.height);
        ObserveValidationCall(pool, ValidationCallPhase::primary, ValidationRoute::camera_raw,
            VerifierPath::original_raw, image.path, decoded);
	}
	modernraw::RepairResult repair;
	if (image.inspection.invalidNextIfd || image.inspection.invalidRafLength) {
		const std::wstring kind = Wide(image.inspection.format.c_str());
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\%s\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory), forensic::TextPointer(kind),
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.raw);
			if (!modernraw::AttemptRepair(image, forensic::TextPointer(stem), repair,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification) || !GroupClosedRepair(repair)) {
				MarkBatchFileError(perf, L"RAW repair", Wide(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.rawRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No matching Windows RAW pixel decoder; container checks completed" :
			"RAW pixel decode was not verified; original mosaic preserved";
	RecordCameraRaw(pool, source, image, decoded, repair);
}

// Keep the ISO BMFF scanner and primary image verdicts distinct.
void RecordHeifAvif(BatchPool& pool, const std::wstring& source,
	const modernheif::Recovered& image, const std::string& decoded,
	const std::string& backend, const modernheif::RepairResult& repair)
{
	if (!pool.heifReport) return;
	const modernheif::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.majorBrand) + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decoded) + "," +
		QuoteCsv(backend) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.boxes) + "," +
		std::to_string(info.metaBoxes) + "," +
		std::to_string(info.itemExtents) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.heifReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.heifReport) != row.size())
		++pool.failures;
}

void InspectAndRepairHeifAvif(BatchPool& pool,
	const std::wstring& source, const modernheif::Recovered& image,
	BatchPerformance& perf)
{
	++pool.heifChecked;
	std::string decoded;
	std::string decodeBackend;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.heifIntegrityMs);
		decoded = modernheif::VerifyImage(image.path, &decodeBackend);
        const auto route = image.inspection.format == "AVIF" ? ValidationRoute::avif :
            image.inspection.format == "HEIC" ? ValidationRoute::heic : ValidationRoute::heif;
        ObserveValidationCall(pool, ValidationCallPhase::primary, route,
            VerifierPath::original_heif, image.path, decoded, decodeBackend);
	}
	modernheif::RepairResult repair;
	if (image.inspection.brokenLastBoxSize) {
		const std::wstring type = Wide(image.inspection.format.c_str());
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\%s\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory), forensic::TextPointer(type),
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.heif);
			if (!modernheif::AttemptRepair(image, forensic::TextPointer(stem), repair,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification) || !GroupClosedRepair(repair)) {
				MarkBatchFileError(perf, L"HEIF/AVIF repair", Wide(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.heifRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"HEIC/AVIF pixel codec unavailable; run Setup_Codecs.cmd once" :
			"Image pixel decode not verified; original file preserved";
	RecordHeifAvif(pool, source, image, decoded, decodeBackend, repair);
}

void RecordExtraImage(BatchPool& pool, const std::wstring& source,
	const modernextra::Recovered& image, const std::string& decoded,
	const modernextra::RepairResult& repair)
{
	if (!pool.extraReport) return;
	const modernextra::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(Wide(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.verdict) + "," +
		QuoteCsv(decoded) + "," + std::to_string(info.bytes) + "," +
		std::to_string(info.sourceOffset) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(Wide(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail.empty() ? info.detail : repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.extraReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.extraReport) != row.size())
		++pool.failures;
}

void InspectAndRepairExtraImage(BatchPool& pool,
	const std::wstring& source, const modernextra::Recovered& image,
	BatchPerformance& perf, admission::RasterMemo& repeated)
{
	++pool.extraChecked;
	std::string decoded;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.extraIntegrityMs);
		const auto& format = image.inspection.format;
        const auto route = ExtraImageRoute(format);
        auto verified = pool.validation.Verify(image.path, route, [&] {
            return modernextra::VerifyImage(image.path, &repeated);
        }, 0, 0, {}, &repeated);
        ObserveServiceCall(pool, image.path, verified);
        decoded = std::move(verified.status);
	}
	modernextra::RepairResult repaired;
	if (image.inspection.repairable) {
		const std::wstring type = Wide(image.inspection.format.c_str());
		std::wstring stem;
		stem = forensic::Format(L"%s\\!repair\\%s\\%s.recovered.export",
			forensic::TextPointer(pool.job.extractDirectory), forensic::TextPointer(type),
			forensic::TextPointer(Wide(PathFileName(image.path.c_str()))));
		EnsureRepairDirectory(stem);
		{
			ScopedBatchStage timer(perf.repairMs, perf.repairTimes.extra);
			if (!modernextra::AttemptRepair(image, forensic::TextPointer(stem), repaired,
				ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification, RepairDestination)) {
				MarkBatchFileError(perf, L"Extra image repair", Wide(repaired.detail.c_str()));
				++pool.failures;
			}
		}
		if (repaired.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repaired.status == "REPAIRED" ||
			repaired.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.extraRepaired; ++perf.recoveredCopies;
		}
	}
    if (repaired.status=="UNVERIFIED" && !repaired.outputPath.empty())
        ++(image.inspection.format=="GIF" ? pool.unverifiedGif : pool.unverifiedBmp);
    if (decoded!="DECODE_OK" && image.inspection.format=="GIF" &&
        (repaired.status=="UNVERIFIED" || repaired.status=="NO_CHANGE")) {
        ScopedBatchStage timer(perf.repairMs,perf.repairTimes.extra);
        const auto path=pool.job.extractDirectory+L"\\!repair\\GIF\\02_partial\\unknown\\"+
            PathFileName(image.path)+L".recovered.export.prefix.gif";
        TrackPartial(pool,perf,review::Gif(image,path,{ExportMinBytes(pool),ExportLimitBytes(pool)}),repaired,false);
    }
	if (decoded != "DECODE_OK" && repaired.status == "NO_CHANGE")
		repaired.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No compatible Windows pixel codec; structural inspection only" :
			"Pixel decode did not pass; original preserved";
	RecordExtraImage(pool, source, image, decoded, repaired);
}

// Called immediately after EACH extraction, inside the same worker thread.
// The Deep result is reused: a valid JPEG is inspected only once, and a
// candidate is fully decoded only when an actual repair was attempted.
modernjpeg::RepairResult TryAutoRepair(BatchPool& pool,
	const std::wstring& exported,
	const modernjpeg::IntegrityResult& inspection)
{
	std::wstring stem;
	stem = forensic::Format(L"%s\\!repair\\JPEG\\%s.recovered.export",
		forensic::TextPointer(pool.job.extractDirectory),
		forensic::TextPointer(Wide(PathFileName(exported))));
	// Directory creation is idempotent across independent batch workers.
    if (inspection.verdict!="DECODE_OK" || !inspection.huffmanTables) {
        EnsureRepairDirectory(stem);
    }
	modernjpeg::RepairResult repair;
	if (!modernjpeg::RepairExistingJpeg(forensic::TextPointer(exported), forensic::TextPointer(stem),
		repair, &inspection, ExportLimitBytes(pool), ExportMinBytes(pool), pool.job.observer.repairVerification,
		ImageValidation::VerifyJpegCandidate, RepairDestination))
		++pool.failures;
	if (pool.job.observer.jpegCandidate && repair.pixels != modernjpeg::PixelProof::not_requested)
		pool.job.observer.jpegCandidate(pool.job.observer.context, repair);
	if (repair.status == "SKIPPED_SIZE_LIMIT") ++pool.repairedSizeSkipped;
	// The recovery report refers to the extracted JPEG, NOT the raw disk
	// image, so every attempt can be traced to its exact exported bytes.
    ObserveValidationCall(pool, ValidationCallPhase::repair_outcome, ValidationRoute::jpeg,
        VerifierPath::original_jpeg, exported, repair.status, repair.after.decoder);
	RecordRepair(pool, exported, repair);
	return repair;
}

// A decoded image is checked once here, then the immutable inspection result
// is passed to the repair engine. Time both actions separately for diagnostics.
void InspectAndRepair(BatchPool& pool,
	const std::wstring& source, const std::wstring& exported, BatchPerformance& perf,
    admission::JpegMemo& sameInput)
{
	modernjpeg::IntegrityResult inspection;
	{
		ScopedBatchStage timer(perf.integrityMs, perf.jpegIntegrityMs, &perf.decoderMetrics.jpegWaitNs);
		inspection = CheckRecoveredJpeg(pool, source, exported, sameInput);
	}
	++perf.checked;
	perf.structureMs += inspection.structureMs;
	perf.wicMs += inspection.decoderMs;
	modernjpeg::RepairResult repair;
	{
		ScopedBatchStage timer(perf.repairMs, perf.repairTimes.jpeg, &perf.decoderMetrics.jpegWaitNs);
		repair = TryAutoRepair(pool, exported, inspection);
	}
	perf.repairWriteMs += repair.writeMs;
	perf.wicMs += repair.after.decoderMs;
	if (repair.status == "UNVERIFIED" && !repair.outputPath.empty()) {
        RecordBatchIssue(pool, exported, L"UNVERIFIED_COPY", Wide(repair.outputPath.c_str()));
    }
    if (repair.status == "IO_ERROR")
		MarkBatchFileError(perf, L"JPEG repair", Wide(repair.detail.c_str()));
	if (repair.status == "SKIPPED_SIZE_LIMIT") ++perf.skippedRepair;
	if (repair.status == "REPAIRED") {
		++perf.repaired; ++perf.recoveredCopies;
	}
}

void PostBatchThrottled(BatchPool& pool, unsigned current, const std::wstring& file,
	bool completed, bool stageTransition = false, bool statusOnly = false)
{
    const std::uint32_t worker = ThreadIdentifier();
    if (completed) pool.activeStages.Finish(worker);
    else if (statusOnly) pool.activeStages.Update(worker, file);
	const std::uint32_t now = TickCount();
	std::atomic<std::uint32_t>& clock = statusOnly ? pool.lastStageNotice : pool.lastNotice;
	std::uint32_t previous = clock.load();
    const bool lastRemaining = completed && current < pool.total && pool.total - current == 1;
	if (stageTransition || current == pool.total || lastRemaining || now - previous >= 150) {
		if (stageTransition) clock.store(now);
        if (stageTransition || current == pool.total || lastRemaining || clock.compare_exchange_strong(previous, now)) {
            const auto active = pool.activeStages.Read(worker);
            std::wstring label = active.label;
            if (active.count > 1) {
                std::wstring suffix;
                suffix = forensic::Format(L" | active: %u", static_cast<unsigned>(active.count));
                label += suffix;
            }
            PostBatchProgress(pool.job.observer, current, pool.total, file, completed, false, label);
        }
	}
}

// Status-only notices never become file-completion events or output reports.
// Large inputs force finite major-stage transitions, so a preceding quick phase
// cannot hide the next long phase. Small-file batches retain a bounded status
// rate. Their separate clock does not suppress existing completion notices.
void PostBatchStage(BatchPool& pool, const std::wstring& file, const wchar_t* stage, std::uint64_t inputBytes)
{
    try {
        const bool force = inputBytes >= 64ULL * 1024 * 1024;
        const std::wstring label = L"Stage: " + Wide(stage) + L" | " +
            Wide(PathFileName(forensic::TextPointer(file)));
        // Keep the latest phase even when its UI notice is throttled. Another
        // worker finishing must not hide the input that is still processing.
        pool.activeStages.Update(ThreadIdentifier(), label);
        if (!force && TickCount() - pool.lastStageNotice.load() < 150) return;
        PostBatchThrottled(pool, pool.finished.load(), label, false, force, true);
    }  catch (...) {
        // Diagnostic allocation/transport failure cannot interrupt recovery.
    }
}

struct RawBatchProgressContext {
    BatchPool* pool;
    const std::wstring* file;
    bool forceFirst;
    bool sentAny;
};

void ReportRawBatchProgress(const modernraw::Progress& progress, void* opaque)
{
    try {
        RawBatchProgressContext& context = *static_cast<RawBatchProgressContext*>(opaque);
        const bool force = context.forceFirst && !context.sentAny;
        if (!force && TickCount() - context.pool->lastStageNotice.load() < 150) return;
        std::wstring detail;
        const char* stage = progress.stage ? progress.stage : "";
        if (std::strncmp(stage, "scratch-", 8) == 0) {
            detail = forensic::Format(L"Stage: RAW %hs work=%I64u/%I64u rehash=%I64u tempIO=%I64u/%I64uMiB",
                stage, static_cast<unsigned long long>(progress.scratchDone),
                static_cast<unsigned long long>(progress.scratchTotal),
                static_cast<unsigned long long>(progress.scratchRehashes),
                static_cast<unsigned long long>(progress.scratchReadBytes / (1024 * 1024)),
                static_cast<unsigned long long>(progress.scratchWriteBytes / (1024 * 1024)));
        } else if (std::strcmp(stage, "subifds") == 0) {
            detail = forensic::Format(L"Stage: RAW %hs array=%I64u/%I64u pending=%I64u visited=%I64u IFD=%I64u",
                stage, static_cast<unsigned long long>(progress.arrayIndex),
                static_cast<unsigned long long>(progress.arrayCount),
                static_cast<unsigned long long>(progress.pending), static_cast<unsigned long long>(progress.visited),
                static_cast<unsigned long long>(progress.ifdOffset));
        } else if (progress.candidateActive || std::strcmp(stage, "candidate-leave") == 0) {
            detail = forensic::Format(L"Stage: RAW %hs IFD=%I64u entry=%I64u/%I64u pending=%I64u visited=%I64u",
                stage, static_cast<unsigned long long>(progress.ifdOffset),
                static_cast<unsigned long long>(progress.entryIndex), static_cast<unsigned long long>(progress.entryCount),
                static_cast<unsigned long long>(progress.pending), static_cast<unsigned long long>(progress.visited));
        } else {
            detail = forensic::Format(L"Stage: RAW %hs source=%I64u/%I64u", stage,
                static_cast<unsigned long long>(progress.absoluteOffset),
                static_cast<unsigned long long>(progress.inputBytes));
        }
        std::wstring candidate;
        candidate = forensic::Format(L" | candidate@%I64u | ", static_cast<unsigned long long>(progress.candidateOffset));
        const std::wstring label = detail + candidate +
            Wide(PathFileName(forensic::TextPointer(*context.file)));
        context.sentAny = true;
        PostBatchThrottled(*context.pool, context.pool->finished.load(), label, false, force, true);
    }  catch (...) {
        // This adapter owns MFC exceptions; the portable parser need not know
        // their pointer ownership convention, and recovery always continues.
    }
}

// Screen-only HEIF progress; no per-input diagnostic files are opened.
void ReportHeifBatchProgress(const modernheif::Progress& progress, void* opaque)
{
    try {
        RawBatchProgressContext& context = *static_cast<RawBatchProgressContext*>(opaque);
        const bool force = context.forceFirst && !context.sentAny;
        if (!force && TickCount() - context.pool->lastStageNotice.load() < 150) return;
        std::wstring detail;
        detail = forensic::Format(L"Stage: HEIF %hs values=%I64u/%I64u box=%hs@%I64u candidate@%I64u | %s",
            progress.stage ? progress.stage : "", static_cast<unsigned long long>(progress.arrayIndex),
            static_cast<unsigned long long>(progress.arrayCount), progress.boxType,
            static_cast<unsigned long long>(progress.candidateOffset + progress.boxRelative),
            static_cast<unsigned long long>(progress.candidateOffset),
            PathFileName(forensic::TextPointer(*context.file)));
        context.sentAny = true;
        PostBatchThrottled(*context.pool, context.pool->finished.load(), detail, false, force, true);
    }
    catch (...) {} // Screen transport cannot interrupt extraction.
}

// Every input is scanned, including TXT files containing report-like headers.
// Output roots are kept separate by the Batch dialog; file content is not an exclusion rule.
struct UnifiedOutputCounts
{
	unsigned jpegModern = 0;
	unsigned jpegLegacy = 0;
	unsigned pngApng = 0;
	unsigned webp = 0;
	unsigned tiffDng = 0;
	unsigned cameraRaw = 0;
	unsigned heifAvif = 0;
	unsigned extra = 0;
};

// Flush the SCAN row before invoking any potentially fragile image parser.
// The DONE row records how many originals each family actually extracted.
void RecordUnifiedSignature(BatchPool& pool, const std::wstring& source,
	unsigned index, const char* phase, bool indexed,
	const modernscan::Index& signatureIndex,
	const modernscan::Statistics& scan,
	const UnifiedOutputCounts& outputs, const std::string& status,
	double wallMs)
{
	if (!pool.unifiedReport) return;
	std::string row = QuoteCsv(ToUtf8(source)) + "," +
		std::to_string(index) + "," +
		std::to_string(ThreadIdentifier()) + "," +
		QuoteCsv(phase) + "," + (indexed ? "UNIFIED" : "LEGACY_FALLBACK") + "," +
		std::to_string(scan.inputBytes) + "," +
		std::to_string(scan.bytesRead) + "," +
		std::to_string(scan.scanBlocks) + "," +
		std::to_string(scan.scanMs);
	for (unsigned f = 0; f < modernscan::kFamilies; ++f) {
		const auto family = static_cast<modernscan::Family>(f);
		row += "," + std::to_string(signatureIndex.Count(family));
		row += "," + std::to_string(signatureIndex.saturated[f] ? 1 : 0);
		row += "," + std::to_string(signatureIndex.occupiedBlocks[f]);
		row += "," + std::to_string(indexed &&
			scan.scanBlocks >= signatureIndex.occupiedBlocks[f] ?
			scan.scanBlocks - signatureIndex.occupiedBlocks[f] : 0);
	}
	row += "," + std::to_string(outputs.jpegModern) +
		"," + std::to_string(outputs.jpegLegacy) +
		"," + std::to_string(outputs.pngApng) +
		"," + std::to_string(outputs.webp) +
		"," + std::to_string(outputs.tiffDng) +
		"," + std::to_string(outputs.cameraRaw) +
		"," + std::to_string(outputs.heifAvif) +
		"," + std::to_string(outputs.extra) +
		"," + std::to_string(wallMs) +
		"," + QuoteCsv(status) + "," + QuoteCsv(scan.error) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.unifiedReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.unifiedReport) != row.size() ||
		std::fflush(pool.unifiedReport) != 0) ++pool.failures;
}

class ActiveBatchFileScope {
    BatchPool& pool_;
    const std::uint32_t worker_ = ThreadIdentifier();
public:
    ActiveBatchFileScope(BatchPool& pool, const std::wstring& file) : pool_(pool) {
        pool_.activeStages.Start(worker_, L"Stage: Starting | " +
            Wide(PathFileName(forensic::TextPointer(file))));
    }
    ~ActiveBatchFileScope() { pool_.activeStages.Finish(worker_); }
};

struct VideoBatchProgressContext {BatchPool* pool;const std::wstring* file;};
void ReportVideoBatchProgress(const modernvideo::Progress& p,void* opaque)
{
    try {
        auto& c=*static_cast<VideoBatchProgressContext*>(opaque);
        std::wstring label;
        label = forensic::Format(L"Stage: Video %s %s offset=%I64u/%I64u candidate@%I64u part=%I64u | %s",
            forensic::TextPointer(Wide(p.stage)),forensic::TextPointer(Wide(p.format)),
            p.position,p.total,p.candidate,p.part,PathFileName(forensic::TextPointer(*c.file)));
        PostBatchThrottled(*c.pool,c.pool->finished.load(),label,false,false,true);
    }  catch(...) {}
}

unsigned RunBatchChild(void* parameter)
{
	RetainThreadCodecApartment();
	BatchPool& pool = *static_cast<BatchPool*>(parameter);
	try {
    static_assert(safeexport::detail::copySlots*safeexport::detail::copyScratchBytes==admission::SharedCopy);
    static_assert(safeexport::detail::smallScratchBytes+2*safeexport::detail::compareScratchBytes==
                  admission::Worker.bytes);
    // Only unclaimed work is cancellable. A file already accepted must
    // still produce the same complete exports, repairs and per-input log.
    admission::Permit worker;
    if (!worker.Wait(admission::Workers(),admission::Worker,pool.job.stopRequested)) {
        if (!pool.job.stopRequested || !pool.job.stopRequested->load()) ++pool.failures;
        return 0;
    }
	// Non-JPEG batches only use standalone carvers. Allocating the legacy
	// parser, its window buffer, pixel decoder, and thread-local log for each
	// PNG/RAW/HEIF worker adds no output and wastes RAM/initialization time.

	std::unique_ptr<LegacyBatchDecoder> legacyDecoder;
	if (pool.extractJpg || pool.job.repairExisting) {

		legacyDecoder = std::make_unique<LegacyBatchDecoder>(pool.job.configuration, *pool.job.signatures);


	}
    // Private to this worker and this batch. Reuse only the last successful
    // staging directory for each family, never a proof or a final filename.
    std::wstring previousPng, previousApng;
	const bool legacyIdctAvx2 = legacyDecoder && legacyDecoder->UsesAvx2Idct();
	for (;;) {
		if (pool.job.stopRequested && pool.job.stopRequested->load()) break;
		const unsigned index = pool.next.fetch_add(1);
		if (index >= pool.total) break;
		// The user may have pressed Stop during the queue claim above.
		if (pool.job.stopRequested && pool.job.stopRequested->load()) break;
		const std::wstring file = pool.catalog.File(index);
        ActiveBatchFileScope activeFile(pool, file);
		PostBatchThrottled(pool, pool.finished.load(), file, false);
		BatchPerformanceScope measure(pool, index, file);
		measure.perf.legacyIdctAvx2 = legacyIdctAvx2;

		try {

			// If an entire EXTRACTED tree was selected, never repair earlier
			// recovered copies again (which would otherwise grow every run).
			if (pool.job.repairExisting) {
				const std::wstring recoveredDir = pool.job.extractDirectory + L"\\JPG_RECOVERED\\";
				const std::wstring repairDir = pool.job.extractDirectory + L"\\!repair\\";
                if (forensic::CompareNoCase(forensic::Left(file, recoveredDir.size()), recoveredDir) == 0 ||
                    forensic::CompareNoCase(forensic::Left(file, repairDir.size()), repairDir) == 0) {
					measure.perf.status = "SKIPPED_RECOVERED";
					const unsigned done = ++pool.finished;
					PostBatchThrottled(pool, done, file, true);
					continue;
				}
			}
			std::uint64_t fileBytes = 0;
			if (!FileSize(file, fileBytes)) {
				measure.perf.status = "MISSING";
				measure.perf.errorDetail = L"Input file disappeared before processing";
				++pool.failures;
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			if (fileBytes == 0) { // File became empty after list enumeration.
				measure.perf.status = "EMPTY";
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			measure.perf.inputBytes = static_cast<std::uint64_t>(fileBytes);
			const std::uint64_t exportLimitBytes = ExportLimitBytes(pool);
			const std::uint64_t minExportBytes = ExportMinBytes(pool);
			if (pool.job.repairExisting) {
				PostBatchStage(pool, file, L"JPEG standalone repair", measure.perf.inputBytes);
				std::wstring stem;
				stem = forensic::Format(L"%s\\!repair\\JPEG\\%08u_%s.recovered.export",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				EnsureRepairDirectory(stem);
				modernjpeg::RepairResult result;
				{
					ScopedBatchStage timer(measure.perf.repairMs, measure.perf.repairTimes.jpeg, &measure.perf.decoderMetrics.jpegWaitNs);
					if (!modernjpeg::RepairExistingJpeg(forensic::TextPointer(file), forensic::TextPointer(stem), result,
                        nullptr, 0, 0, pool.job.observer.repairVerification, ImageValidation::VerifyJpegCandidate, RepairDestination)) {
						MarkBatchFileError(measure.perf, L"Standalone JPEG repair",
							Wide(result.detail.c_str()));
						++pool.failures;
					}
				}
				if (pool.job.observer.jpegCandidate && result.pixels != modernjpeg::PixelProof::not_requested)
					pool.job.observer.jpegCandidate(pool.job.observer.context, result);
				measure.perf.repairWriteMs += result.writeMs;
				measure.perf.structureMs += result.before.structureMs + result.after.structureMs;
				measure.perf.wicMs += result.before.decoderMs + result.after.decoderMs;
				measure.perf.checked++;
				if (result.status == "REPAIRED") {
					++measure.perf.repaired; ++measure.perf.recoveredCopies;
				}
                ObserveValidationCall(pool, ValidationCallPhase::repair_outcome, ValidationRoute::jpeg,
                    VerifierPath::original_jpeg, file, result.status, result.after.decoder);
				RecordRepair(pool, file, result);
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			std::wstring relative = forensic::Slice(file, pool.job.inputDirectory.size());
			if (!relative.empty() && relative[0] != L'\\')
				relative = L"\\" + relative;
			const auto unifiedStart = std::chrono::steady_clock::now();
			modernscan::Index signatureIndex;
			modernscan::Statistics signatureStats;
			UnifiedOutputCounts unifiedOutputs;
			const bool attemptIndex = ShouldBuildSignatureIndex(pool,
				measure.perf.inputBytes);
			bool indexed = false;
			if (attemptIndex) {
					PostBatchStage(pool, file, L"Signature index", measure.perf.inputBytes);
				modernjpeg::ScopedMilliseconds timer(measure.perf.indexMs);
				indexed = TryRecoveryCall([&]() { return modernscan::ScanFile(forensic::TextPointer(file),
					signatureIndex, signatureStats); }, signatureStats.error);
				if (indexed) {
					++pool.unifiedScanned;
					measure.perf.indexMode = "UNIFIED";
				} else {
					++pool.unifiedFallbacks; // Full scans preserve every candidate.
					measure.perf.indexMode = "INDEX_FAILED_FULL_SCAN";
					measure.perf.errorDetail = L"Signature index fallback: " +
						Wide(signatureStats.error.c_str());
				}
			} else {
				++pool.unifiedBypasses;
				signatureStats.inputBytes = measure.perf.inputBytes;
			}
			const modernscan::Index* signatureHints = indexed ? &signatureIndex : NULL;
            // Only these two independent JPEG routes share evidence, and
            // only for byte-identical outputs from this particular input.
            admission::JpegMemo sameInput;
            // One separate proof for repeated raster exports of this input.
            admission::RasterMemo repeatedRaster;
			// Only a completed, non-saturated index can prove that an image
			// family has no candidates. Retain both JPEG engines unconditionally:
			// the legacy forensic decoder has independent recovery semantics.
			const auto hasCandidates = [signatureHints](modernscan::Family family) {
				return !signatureHints || signatureHints->HasCandidates(family);
			};
			RecordUnifiedSignature(pool, file, index, "SCAN", indexed,
				signatureIndex, signatureStats, unifiedOutputs,
				indexed ? "INDEX_READY" : measure.perf.indexMode, 0);
			// The ONLY per-input TXT: the modern 64-bit JPEG carver's report.
			// No report is created if JPG was not selected.
			std::wstring modernLog = pool.job.logDirectory + relative + L"_report.txt";
			std::wstring prefix;
			prefix = forensic::Format(L"%s\\JPG\\%08u_%s.carver.export",
				forensic::TextPointer(pool.job.extractDirectory), index,
				forensic::TextPointer(Wide(PathFileName(file))));

			// Every worker owns an independent decoder. Folder creation is
			// idempotent even when workers encounter the same subdirectory.
			if (pool.extractJpg)
				BuildBatchDirectoryPath(modernLog);
			if (pool.extractJpg)
				BuildBatchDirectoryPath(prefix + L".jpg");

			modernjpeg::Statistics stats;
			std::vector<std::wstring> modernOutputs;
			std::vector<std::wstring> legacyOutputs;
			if (pool.extractJpg) {
					PostBatchStage(pool, file, L"JPEG modern", measure.perf.inputBytes);
				{
					modernjpeg::ScopedMilliseconds timer(measure.perf.modernMs);
					if (!TryRecoveryCall([&]() { return modernjpeg::RecoverFile(forensic::TextPointer(file), forensic::TextPointer(prefix),
						forensic::TextPointer(modernLog), stats, &modernOutputs, signatureHints,
						exportLimitBytes, minExportBytes); }, stats.error)) {
						MarkBatchFileError(measure.perf, L"Modern JPEG",
							Wide(stats.error.c_str()));
						++pool.failures;
					}
				}
				if (!stats.reportError.empty()) {
                        MarkBatchFileError(measure.perf, L"JPEG report (images preserved)",
                            Wide(stats.reportError.c_str())); ++pool.failures;
                    }
                    measure.perf.modernFiles = static_cast<unsigned>(stats.recovered + stats.incomplete);
				measure.perf.skippedModern = stats.skippedSize;
				pool.jpegSizeSkippedModern.fetch_add(stats.skippedSize);
				unifiedOutputs.jpegModern = static_cast<unsigned>(modernOutputs.size());
				measure.perf.modernBytes = stats.exportedBytes;
				measure.perf.candidates = stats.candidates;
				measure.perf.rejected = stats.rejected;
				measure.perf.avx2 = stats.avx2;
				measure.perf.modernReadMs = stats.readMs;
				measure.perf.modernScanMs = stats.scanMs;
				measure.perf.modernParseMs = stats.parseMs;
				measure.perf.modernCopyMs = stats.copyMs;
				// Inspect the modern carver's outputs immediately, even if the
				// subsequent legacy forensic decoder encounters a bad input.
				if (pool.job.autoRepair) {
						if (!modernOutputs.empty()) PostBatchStage(pool, file, L"JPEG modern repair", measure.perf.inputBytes);
					for (std::size_t i = 0; i < modernOutputs.size(); ++i) {
						const std::wstring exported = Wide(modernOutputs[i].c_str());
						ContinueRecoveryStage(pool, measure.perf, L"JPEG repair", [&]() { InspectAndRepair(pool, file, exported, measure.perf, sameInput); });
					}
				}
			}

            if (pool.extractJpg) {
                PostBatchStage(pool, file, L"JPEG legacy", measure.perf.inputBytes);
                modernjpeg::ScopedMilliseconds timer(measure.perf.legacyMs);
                const auto runLegacy = [&](std::uint64_t offset, std::uint64_t viewBytes) {
                    std::string failure;
                    const bool okay = TryRecoveryCall([&]() {
                        legacyDecoder->SetInput(file, modernLog, offset, viewBytes);
                        legacyDecoder->Process(
                            pool.job.extractDirectory, pool.job.formats, index,
                            &legacyOutputs, exportLimitBytes, minExportBytes);
                        return legacyDecoder->IoFailures() == 0;
                    }, failure);
                    if (!okay) {
                        if (failure.empty()) failure = "Cannot read or export a legacy JPEG candidate";
                        MarkBatchFileError(measure.perf, L"Legacy JPEG", Wide(failure.c_str()));
                        ++pool.failures;
                    }
                    const unsigned skipped = legacyDecoder->Skipped();
                    measure.perf.skippedLegacy += skipped;
                    pool.jpegSizeSkippedLegacy.fetch_add(skipped);
                    const modernjpeg::LegacyStageTimings stages = legacyDecoder->Timings();
                    measure.perf.legacyInitialMs += stages.initialMs;
                    measure.perf.legacySearchMs += stages.searchMs;
                    measure.perf.legacyParseMs += stages.parseMs;
                    measure.perf.legacyExportMs += stages.exportMs;
                    measure.perf.legacyLogMs += stages.logMs;
                    measure.perf.legacySearchCalls += stages.searchCalls;
                    measure.perf.legacyParseCalls += stages.parseCalls;
                    measure.perf.legacySignatureSkipBytes += stages.signatureSkipBytes;
                };
                if (fileBytes <= 0xFFFFFFFFULL) runLegacy(0, 0);
                else {
                    modernjpeg::legacylarge::Statistics largeStats;
                    const bool okay = TryRecoveryCall([&]() {
                        return modernjpeg::legacylarge::ForEachCandidateOffset(
                            forensic::TextPointer(file), [&](std::uint64_t offset) {
                                const std::uint64_t bytes = modernjpeg::legacylarge::BoundedSpanBytes(
                                    largeStats.inputBytes - offset, exportLimitBytes);
                                runLegacy(offset, bytes);
                                return true;
                            }, largeStats, signatureHints);
                    }, largeStats.error);
                    if (!okay) {
                        MarkBatchFileError(measure.perf, L"Large-file legacy JPEG scan", Wide(largeStats.error.c_str()));
                        ++pool.failures;
                    }
                }
                measure.perf.legacyFiles = static_cast<unsigned>(legacyOutputs.size());
                unifiedOutputs.jpegLegacy = static_cast<unsigned>(legacyOutputs.size());
            }

			if (pool.job.autoRepair) {
					if (!legacyOutputs.empty()) PostBatchStage(pool, file, L"JPEG legacy repair", measure.perf.inputBytes);
				for (std::size_t i = 0; i < legacyOutputs.size(); ++i) {
					ContinueRecoveryStage(pool, measure.perf, L"Legacy JPEG repair", [&]() { InspectAndRepair(pool, file, legacyOutputs[i], measure.perf, sameInput); });
				}
			}
			// New independent PNG/APNG module. Runs only when selected and only
			// after both original JPEG extractors have finished this input.
			if ((pool.extractPng || pool.extractApng) &&
				hasCandidates(modernscan::Family::Png)) {
					PostBatchStage(pool, file, L"PNG/APNG", measure.perf.inputBytes);
				std::wstring pngPrefix;
				pngPrefix = forensic::Format(L"%s\\PNG\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				BuildBatchDirectoryPath(pngPrefix + L".png");
				modernpng::Statistics pngStats;
				std::vector<modernpng::Recovered> pngOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.pngMs);
				if (!TryRecoveryCall([&]() { return modernpng::CarveFile(forensic::TextPointer(file), forensic::TextPointer(pngPrefix),
					std::wstring(), pool.extractPng, pool.extractApng,
					pool.job.autoRepair, pngStats, &pngOutputs, signatureHints,
					exportLimitBytes, minExportBytes); }, pngStats.error)) {
					MarkBatchFileError(measure.perf, L"PNG/APNG",
						Wide(pngStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedPng = pngStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(pngStats.skippedSize);
				for (const auto& entry : pngOutputs) {
					if (entry.inspection.animated) {
						++pool.apngExtracted; ++measure.perf.apngFiles;
					} else {
						++pool.pngExtracted; ++measure.perf.pngFiles;
					}
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"PNG repair", [&]() {
                            InspectAndRepairPng(pool, file, entry, measure.perf, repeatedRaster,
                                entry.inspection.animated ? previousApng : previousPng);
                        });
				}
				unifiedOutputs.pngApng = static_cast<unsigned>(pngOutputs.size());
			}
			// WebP is a separate RIFF scanner. Do not route it through either
			// JPEG decoder, and preserve its original file bytes and naming.
			if (pool.extractWebp && hasCandidates(modernscan::Family::Webp)) {
					PostBatchStage(pool, file, L"WebP", measure.perf.inputBytes);
				std::wstring webpPrefix;
				webpPrefix = forensic::Format(L"%s\\WEBP\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				BuildBatchDirectoryPath(webpPrefix + L".webp");
				modernwebp::Statistics webpStats;
				std::vector<modernwebp::Recovered> webpOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.webpMs);
				if (!TryRecoveryCall([&]() { return modernwebp::CarveFile(forensic::TextPointer(file), forensic::TextPointer(webpPrefix),
					std::wstring(), pool.job.autoRepair, webpStats, &webpOutputs,
					signatureHints, exportLimitBytes, minExportBytes); }, webpStats.error)) {
					MarkBatchFileError(measure.perf, L"WebP",
						Wide(webpStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedWebp = webpStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(webpStats.skippedSize);
				for (const auto& entry : webpOutputs) {
					++pool.webpExtracted; ++measure.perf.webpFiles;
					if (entry.inspection.animated) ++pool.webpAnimated;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"WebP repair", [&]() { InspectAndRepairWebp(pool, file, entry, measure.perf, repeatedRaster); });
				}
				unifiedOutputs.webp = static_cast<unsigned>(webpOutputs.size());
			}
			// Independent TIFF / BigTIFF / DNG forensic extraction, including
			// images embedded inside disk dumps and arbitrary input files.
			if ((pool.extractTiff || pool.extractDng) &&
				hasCandidates(modernscan::Family::Tiff)) {
					PostBatchStage(pool, file, L"TIFF/DNG", measure.perf.inputBytes);
				std::wstring tiffPrefix, dngPrefix;
				tiffPrefix = forensic::Format(L"%s\\TIFF\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				dngPrefix = forensic::Format(L"%s\\DNG\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				if (pool.extractTiff) BuildBatchDirectoryPath(tiffPrefix + L".tif");
				if (pool.extractDng) BuildBatchDirectoryPath(dngPrefix + L".dng");
				moderntiff::Statistics tiffStats;
				std::vector<moderntiff::Recovered> tiffOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.tiffMs);
				if (!TryRecoveryCall([&]() { return moderntiff::CarveFile(forensic::TextPointer(file), forensic::TextPointer(tiffPrefix),
					forensic::TextPointer(dngPrefix), std::wstring(),
					pool.extractTiff, pool.extractDng,
					pool.job.autoRepair, tiffStats, &tiffOutputs, signatureHints,
					exportLimitBytes, minExportBytes); }, tiffStats.error)) {
					MarkBatchFileError(measure.perf, L"TIFF/DNG",
						Wide(tiffStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedTiff = tiffStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(tiffStats.skippedSize);
				for (const auto& entry : tiffOutputs) {
					if (entry.inspection.dng) {
						++pool.dngExtracted; ++measure.perf.dngFiles;
					} else {
						++pool.tiffExtracted; ++measure.perf.tiffFiles;
					}
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"TIFF repair", [&]() { InspectAndRepairTiffDng(pool, file, entry, measure.perf, repeatedRaster); });
				}
				unifiedOutputs.tiffDng = static_cast<unsigned>(tiffOutputs.size());
			}
			// Camera RAW formats share one signature pass per input. No
			// single-image splitting and no replacement of any older decoder.
			if (!pool.rawFormats.empty() &&
				hasCandidates(modernscan::Family::Raw)) {
					PostBatchStage(pool, file, L"Camera RAW", measure.perf.inputBytes);
				std::wstring rawPrefix;
				rawPrefix = forensic::Format(L"%s\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				for (const auto& fmt : pool.rawFormats) {
					const std::wstring type = Wide(fmt.c_str());
					const std::wstring folder = pool.job.extractDirectory + L"\\" +
						type + L"\\dummy.export.raw";
					BuildBatchDirectoryPath(folder);
				}
				modernraw::Statistics rawStats;
				std::vector<modernraw::Recovered> rawOutputs;
					RawBatchProgressContext rawProgress = { &pool, &file, measure.perf.inputBytes >= 64ULL * 1024 * 1024, false };
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.rawMs);
				if (!TryRecoveryCall([&]() { return modernraw::CarveFile(forensic::TextPointer(file), forensic::TextPointer(rawPrefix),
					std::wstring(), pool.rawFormats, pool.job.autoRepair,
					rawStats, &rawOutputs, signatureHints, exportLimitBytes,
						minExportBytes, &ReportRawBatchProgress, &rawProgress); }, rawStats.error)) {
					MarkBatchFileError(measure.perf, L"Camera RAW",
						Wide(rawStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedRaw = rawStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(rawStats.skippedSize);
				for (const auto& entry : rawOutputs) {
					++pool.rawExtracted; ++measure.perf.rawFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"RAW repair", [&]() { InspectAndRepairCameraRaw(pool, file,
							entry, measure.perf); });
				}
				unifiedOutputs.cameraRaw = static_cast<unsigned>(rawOutputs.size());
			}
			// HEIC/HEIF/AVIF share one ISO BMFF scan with TXT output disabled.
			if (!pool.heifFormats.empty() &&
				hasCandidates(modernscan::Family::Heif)) {
					PostBatchStage(pool, file, L"HEIC/HEIF/AVIF", measure.perf.inputBytes);
				std::wstring heifPrefix;
				heifPrefix = forensic::Format(L"%s\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				for (const auto& fmt : pool.heifFormats) {
					const std::wstring type = Wide(fmt.c_str());
					BuildBatchDirectoryPath(pool.job.extractDirectory + L"\\" +
						type + L"\\dummy.export.heif");
				}
				modernheif::Statistics heifStats;
				std::vector<modernheif::Recovered> heifOutputs;
                RawBatchProgressContext heifProgress = { &pool, &file,
                    measure.perf.inputBytes >= 64ULL * 1024 * 1024, false };
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.heifMs);
				if (!TryRecoveryCall([&]() { return modernheif::CarveFile(forensic::TextPointer(file), forensic::TextPointer(heifPrefix),
					std::wstring(), pool.heifFormats, pool.job.autoRepair,
					heifStats, &heifOutputs, signatureHints, exportLimitBytes,
					minExportBytes, &ReportHeifBatchProgress, &heifProgress); }, heifStats.error)) {
					MarkBatchFileError(measure.perf, L"HEIC/HEIF/AVIF",
						Wide(heifStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedHeif = heifStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(heifStats.skippedSize);
                if (pool.job.autoRepair && !heifOutputs.empty())
                    PostBatchStage(pool, file, L"HEIF/AVIF repair", measure.perf.inputBytes);
				for (const auto& entry : heifOutputs) {
					++pool.heifExtracted; ++measure.perf.heifFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"HEIF repair", [&]() { InspectAndRepairHeifAvif(pool, file,
							entry, measure.perf); });
				}
				unifiedOutputs.heifAvif = static_cast<unsigned>(heifOutputs.size());
			}
			// Independent extra formats: GIF, BMP, PSD/PSB, JPEG 2000 and JXL.
			// The existing JPEG/PNG/WebP/TIFF/RAW/HEIF paths are unchanged.
			if (!pool.extraFormats.empty() &&
				hasCandidates(modernscan::Family::Extra)) {
					PostBatchStage(pool, file, L"Extra images", measure.perf.inputBytes);
				std::wstring extraPrefix;
				extraPrefix = forensic::Format(L"%s\\%08u_%s",
					forensic::TextPointer(pool.job.extractDirectory), index,
					forensic::TextPointer(Wide(PathFileName(file))));
				for (const auto& fmt : pool.extraFormats) {
					const std::wstring type = Wide(fmt.c_str());
					BuildBatchDirectoryPath(pool.job.extractDirectory + L"\\" +
						type + L"\\dummy.export.extra");
				}
                modernextra::ResourceVisitor resource;
                if (pool.job.autoRepair && std::find(pool.extraFormats.begin(),pool.extraFormats.end(),"BMP")!=pool.extraFormats.end()) {
                    resource=[&](FILE* stream,std::uint64_t at,std::uint64_t remaining) {
                        const auto name=std::to_wstring(index)+L"_"+std::to_wstring(at);
                        const auto root=pool.job.extractDirectory+L"\\!repair\\";
                        auto& metrics=measure.perf.decoderMetrics;
                        const auto waitStart=metrics.waitNs;
                        const auto result=review::Dib(stream,at,remaining,
                            root+L"BMP\\01_verified\\"+name+L".recovered.export.dib.bmp",
                            root+L"ICO\\01_verified\\"+name+L".recovered.export.resource.ico",
                            {minExportBytes,exportLimitBytes},pool.resources);
                        metrics.resourceWaitNs+=metrics.waitNs-waitStart;
                        if (result.state==review::State::ioError) {
                            MarkBatchFileError(measure.perf,L"Embedded DIB",L"Resource read or output error");
                            ++pool.failures;
                        } else if (result.state==review::State::outside) {
                            ++pool.repairedSizeSkipped;
                            ++measure.perf.skippedRepair;
                        } else if (result.state==review::State::saved || result.state==review::State::reused) {
                            if (result.state==review::State::reused) ++pool.resourceDuplicates;
                            else {
                                ++(result.icon ? pool.iconCount : pool.dibCount);
                                ++measure.perf.recoveredCopies;
                            }
                            RecordResource(pool,file,at,result);
                        }
                        return true;
                    };
                }
				modernextra::Statistics extraStats;
				std::vector<modernextra::Recovered> extraOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.extraMs);
				if (!TryRecoveryCall([&]() { return modernextra::CarveFile(forensic::TextPointer(file), forensic::TextPointer(extraPrefix),
					std::wstring(), pool.extraFormats, extraStats, &extraOutputs,
					signatureHints, exportLimitBytes, minExportBytes, &pool.jpeg2000Index,resource); }, extraStats.error)) {
					MarkBatchFileError(measure.perf, L"Additional images",
						Wide(extraStats.error.c_str()));
					++pool.failures;
				}
				}
				pool.jpeg2000Duplicates.fetch_add(extraStats.duplicates);
				measure.perf.skippedExtra = extraStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(extraStats.skippedSize);
				for (const auto& entry : extraOutputs) {
					++pool.extraExtracted; ++measure.perf.extraFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, L"Additional image repair", [&]() { InspectAndRepairExtraImage(pool, file,
							entry, measure.perf, repeatedRaster); });
				}
				unifiedOutputs.extra = static_cast<unsigned>(extraOutputs.size());
			}
            if(!pool.videoFormats.empty()) {
                PostBatchStage(pool,file,L"Video",measure.perf.inputBytes);
                std::wstring videoPrefix;
                videoPrefix = forensic::Format(L"%s\\VIDEO\\%08u_%s",forensic::TextPointer(pool.job.extractDirectory),
                    index,PathFileName(forensic::TextPointer(file)));
                BuildBatchDirectoryPath(videoPrefix+L".mp4");
                modernvideo::Statistics video;
                VideoBatchProgressContext context={&pool,&file};
                const bool okay=TryRecoveryCall([&]() {
                    return modernvideo::CarveFile(forensic::TextPointer(file),forensic::TextPointer(videoPrefix),
                        pool.videoFormats,video,pool.job.videoMaxBytes,pool.job.videoMinBytes,
                        [&](const modernvideo::Recovered& r) {return RecordVideoPart(pool,file,r);},
                        &pool.videoIndex,&ReportVideoBatchProgress,&context);
                },video.error);
                pool.videoStreams.fetch_add(video.streams);pool.videoParts.fetch_add(video.parts);
                pool.videoReused.fetch_add(video.reused);pool.videoSkipped.fetch_add(video.skippedSize);
                if(!okay) {
                    MarkBatchFileError(measure.perf,L"Video",Wide(video.error.c_str()));++pool.failures;
                    RecordBatchIssue(pool,file,L"VIDEO_ERROR",Wide(video.error.c_str()));
                }
            }
			const double unifiedWallMs = std::chrono::duration<double, std::milli>(
				std::chrono::steady_clock::now() - unifiedStart).count();
			RecordUnifiedSignature(pool, file, index, "DONE", indexed,
				signatureIndex, signatureStats, unifiedOutputs,
				measure.perf.status, unifiedWallMs);
		}  catch (const std::exception& ex) {
			MarkBatchFileError(measure.perf, L"Batch input", Wide(ex.what()));
			++pool.failures;
		} catch (...) {
			MarkBatchFileError(measure.perf, L"Batch input",
				L"Unexpected exception during processing");
			++pool.failures;
		}
		const unsigned done = ++pool.finished;
		PostBatchThrottled(pool, done, file, true);
	}
	}  catch (...) {
		++pool.failures;
	}
	return 0;
}

struct BatchChildThreads {
    std::vector<std::thread> threads;
    std::latch start{1};
    bool released = false;
    void Release() noexcept { if (!released) { released = true; start.count_down(); } }
    void Join() noexcept {
        Release();
        for (auto& thread : threads) if (thread.joinable()) thread.join();
        threads.clear();
    }
    ~BatchChildThreads() { Join(); }
};

void FinishBatchManifest(BatchPool& pool, bool stopped, double wallMs)
{
	if (!pool.manifestReport) return;
	const unsigned completed = pool.finished.load();
	const unsigned failures = pool.failures.load();
	std::wstring details;
	details = forensic::Format(L"Processed %u of %u input files; %u errors",
		completed, pool.total, failures);
	const std::uint64_t repaired =
		static_cast<std::uint64_t>(pool.measuredRepaired) +
		pool.pngRepaired.load() + pool.webpRepaired.load() +
		pool.tiffRepaired.load() + pool.rawRepaired.load() +
		pool.heifRepaired.load() + pool.extraRepaired.load() + pool.dibCount.load() + pool.iconCount.load();
	const std::string row =
		"\"__TOTAL__\"," + std::string(stopped ? "STOPPED" :
			(failures ? "FAILED" : "COMPLETED")) + "," +
		QuoteCsv(ToUtf8(details)) + "," +
		std::to_string(pool.manifestInputBytes) + "," +
		std::to_string(pool.modernExtracted) + "," +
		std::to_string(pool.legacyExtracted) + "," +
		std::to_string(pool.pngExtracted.load()) + "," +
		std::to_string(pool.apngExtracted.load()) + "," +
		std::to_string(pool.webpExtracted.load()) + "," +
		std::to_string(pool.tiffExtracted.load()) + "," +
		std::to_string(pool.dngExtracted.load()) + "," +
		std::to_string(pool.rawExtracted.load()) + "," +
		std::to_string(pool.heifExtracted.load()) + "," +
		std::to_string(pool.extraExtracted.load()) + "," +
		std::to_string(repaired) + "," +
		std::to_string(pool.jpegSizeSkippedModern.load()) + "," +
		std::to_string(pool.jpegSizeSkippedLegacy.load()) + "," +
		std::to_string(pool.manifestSkippedPng) + "," +
		std::to_string(pool.manifestSkippedWebp) + "," +
		std::to_string(pool.manifestSkippedTiff) + "," +
		std::to_string(pool.manifestSkippedRaw) + "," +
		std::to_string(pool.manifestSkippedHeif) + "," +
		std::to_string(pool.manifestSkippedExtra) + "," +
		std::to_string(pool.repairedSizeSkipped.load()) + "," +
		std::to_string(wallMs) + ",\"TOTAL\"," +
		std::to_string(pool.indexMs) + "," +
		std::to_string(pool.modernMs) + "," +
		std::to_string(pool.legacyMs) + "," +
		std::to_string(pool.pngMs) + "," +
		std::to_string(pool.webpMs) + "," +
		std::to_string(pool.tiffMs) + "," +
		std::to_string(pool.rawMs) + "," +
		std::to_string(pool.heifMs) + "," +
		std::to_string(pool.extraMs) + "," +
		std::to_string(pool.integrityMs) + "," +
		std::to_string(pool.repairMs) + "," +
		std::to_string(pool.jpegIntegrityMs) + "," +
		std::to_string(pool.pngIntegrityMs) + "," +
		std::to_string(pool.webpIntegrityMs) + "," +
		std::to_string(pool.tiffIntegrityMs) + "," +
		std::to_string(pool.rawIntegrityMs) + "," +
		std::to_string(pool.heifIntegrityMs) + "," +
		std::to_string(pool.extraIntegrityMs) + "," +
		std::to_string(pool.legacyInitialMs) + "," +
		std::to_string(pool.legacySearchMs) + "," +
		std::to_string(pool.legacyParseMs) + "," +
		std::to_string(pool.legacyExportMs) + "," +
		std::to_string(pool.legacyLogMs) + "," +
		std::to_string(pool.legacySearchCalls) + "," +
		std::to_string(pool.legacyParseCalls) + "," +
		std::to_string(pool.legacySignatureSkipBytes) + "\r\n";
	if (std::fwrite(row.data(), 1, row.size(), pool.manifestReport) != row.size() ||
		std::fflush(pool.manifestReport) != 0) ++pool.failures;
}

// On Windows 10 / Server 2019 and earlier, newly created threads inherit
// one processor group (at most 64 logical CPUs). A pool of 128 threads alone
// therefore does not use all groups. Discover their REAL active masks and
// assign native workers across groups before releasing their start latch. Windows
// 11 / Server 2022 can distribute groups automatically, but explicit even
// distribution also works there. Do nothing when there is just one group.
#if defined(_WIN64)
std::vector<GROUP_AFFINITY> EnumerateActiveProcessorGroups()
{
	std::vector<GROUP_AFFINITY> groups;
	DWORD required = 0;
	::GetLogicalProcessorInformationEx(RelationGroup, NULL, &required);
	if (!required || ::GetLastError() != ERROR_INSUFFICIENT_BUFFER)
		return groups;
	std::vector<BYTE> buffer(required);
	if (!::GetLogicalProcessorInformationEx(RelationGroup,
		reinterpret_cast<PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX>(buffer.data()),
		&required))
		return groups;
	const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX* info =
		reinterpret_cast<const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX*>(buffer.data());
	if (info->Relationship != RelationGroup || info->Size > required)
		return groups;
	const WORD count = info->Group.ActiveGroupCount;
	if (!count || info->Size < sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX) +
		static_cast<std::size_t>(count - 1) * sizeof(PROCESSOR_GROUP_INFO))
		return groups;
	for (WORD g = 0; g < count; ++g) {
		const KAFFINITY mask = info->Group.GroupInfo[g].ActiveProcessorMask;
		if (!mask) continue;
		GROUP_AFFINITY affinity = {};
		affinity.Group = g;
		affinity.Mask = mask;
		groups.push_back(affinity);
	}
	return groups;
}
#endif // _WIN64

[[maybe_unused]] BatchResult ExecuteBatch(BatchWorkerContext& context)
{
	BatchWorkerContext* job = &context;
    BatchResult result;
	bool success = true;
	bool stopped = false;
	std::wstring error;
	const modernjpeg::PerfClock::time_point batchStart = modernjpeg::PerfClock::now();

	try {

		// This core builds a read-only file list. Each child creates a
		// separate decoder for full parallel analysis and extraction.
		BatchCatalog core;


		if (job->repairExisting) {
			// Selecting EXTRACTED itself is convenient: prefer its original
			// JPG directory rather than re-reading JPG_RECOVERED copies.
			const std::wstring jpgDir = job->inputDirectory + L"\\JPG";
			if (DirectoryExists(jpgDir))
				job->inputDirectory = jpgDir;
		}
		const modernjpeg::PerfClock::time_point catalogStart = modernjpeg::PerfClock::now();
		core.Enumerate(job->inputDirectory, job->logDirectory,
			job->recurse, !job->repairExisting);
		const double catalogMs = modernjpeg::ElapsedMilliseconds(catalogStart);
		BatchPool pool(*job, core);
		pool.lastNotice = TickCount() - 200;
		pool.lastStageNotice = TickCount() - 200;
		std::wstring formats = L"," + job->formats + L",";
		forensic::MakeUpper(formats);
		pool.extractJpg = job->formats == L"*" ||
			forensic::Find(formats, L",JPG,") >= 0 || forensic::Find(formats, L",JPEG,") >= 0;
		pool.extractPng = !job->repairExisting &&
			(job->formats == L"*" || forensic::Find(formats, L",PNG,") >= 0);
		pool.extractApng = !job->repairExisting &&
			(job->formats == L"*" || forensic::Find(formats, L",APNG,") >= 0);
		pool.extractWebp = !job->repairExisting &&
			(job->formats == L"*" || forensic::Find(formats, L",WEBP,") >= 0);
		pool.extractTiff = !job->repairExisting &&
			(job->formats == L"*" || forensic::Find(formats, L",TIF,") >= 0 ||
			forensic::Find(formats, L",TIFF,") >= 0);
		pool.extractDng = !job->repairExisting &&
			(job->formats == L"*" || forensic::Find(formats, L",DNG,") >= 0);
        if(!job->repairExisting) {
            if(job->formats==L"*")pool.videoFormats.push_back("VIDEO");
            else {
                const char* codes[]={"VIDEO","H264","H265","AV1","VP9","VP8","MPEG2","MPEG4","VC1","MJPEG","OTHER_VIDEO","X264","X265","AV01","VP90"};
                for(auto code:codes) {
                    const std::wstring token=L","+Wide(code)+L",";
                    if(forensic::Find(formats, token)>=0)pool.videoFormats.push_back(code);
                }
            }
        }
		// All supported camera RAW formats are found in a single independent
		// scan of each input. The selection dialog controls the format filter.
		if (!job->repairExisting) {
			const wchar_t* const rawLabels[] = {
				L"NEF", L"CR2", L"ARW", L"RAF",
				L"ORF", L"RW2", L"PEF", L"SRW", L"CR3"
			};
			const char* const rawCodes[] = {
				"NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3"
			};
			for (unsigned i = 0; i < sizeof(rawLabels) / sizeof(rawLabels[0]); ++i) {
				std::wstring needle;
				needle = forensic::Format(L",%s,", rawLabels[i]);
				if (job->formats == L"*" || forensic::Find(formats, needle) >= 0)
					pool.rawFormats.push_back(rawCodes[i]);
			}
		}
		if (!job->repairExisting) {
			const wchar_t* const heifLabels[] = {
				L"HEIC", L"HEIF", L"AVIF"
			};
			const char* const heifCodes[] = { "HEIC", "HEIF", "AVIF" };
			for (unsigned i = 0; i < sizeof(heifLabels) / sizeof(heifLabels[0]); ++i) {
				std::wstring needle;
				needle = forensic::Format(L",%s,", heifLabels[i]);
				if (job->formats == L"*" || forensic::Find(formats, needle) >= 0)
					pool.heifFormats.push_back(heifCodes[i]);
			}
		}
		// Legacy diagnostic CSV files are intentionally excluded from the
		// production build. Automatic Repair still executes for every format.
		if (!job->repairExisting) {
			const wchar_t* const extraLabels[] = {
				L"GIF", L"BMP", L"PSD", L"PSB",
				L"JP2", L"J2K", L"JXL"
			};
			const char* const extraCodes[] = {
				"GIF", "BMP", "PSD", "PSB", "JP2", "J2K", "JXL"
			};
			for (unsigned i = 0; i < sizeof(extraLabels) / sizeof(extraLabels[0]); ++i) {
				std::wstring needle;
				needle = forensic::Format(L",%s,", extraLabels[i]);
				if (job->formats == L"*" || forensic::Find(formats, needle) >= 0)
					pool.extraFormats.push_back(extraCodes[i]);
			}
		}
		// 1.8.6.5 production: all optional REPORTS/*.csv files are disabled.
		// Keep the shared signature index and the original per-input JPG
		// *_report.txt files EXACTLY as in the proven 1.8.6.4.7.2 baseline.
		// Without this report pool.unifiedReport stays null, so the existing
		// RecordUnifiedSignature calls return before doing any CSV work.
		// The full per-input CSV manifest belongs to diagnostic alpha builds.
		// Keep its implementation for regression/debugging, but do not create
		// reports or require a writable REPORTS folder in production 1.8.6.5.9.
		// The supervising thread counts toward the selected limit.
		// Each child uses an independent JPEG decoder and diagnostic log.
        SeedJpeg2000Index(pool);
        for (const std::wstring& folder : core.Errors()) {
            ++pool.failures;
            RecordBatchIssue(pool, folder, L"DIRECTORY_REVIEW", L"Enumeration failed or junction traversal was incomplete");
            PostBatchProgress(job->observer, 0, pool.total,
                L"Review input directory access/traversal: " + folder, false, true);
        }
		BatchChildThreads children;
		const unsigned requestedWorkers = std::max(1u, std::min(job->workers, 128u));
		const unsigned concurrency = std::min(requestedWorkers, pool.total);
#if defined(_WIN64)
		const std::vector<GROUP_AFFINITY> processorGroups =
			EnumerateActiveProcessorGroups();
		unsigned groupAssigned = 0;
#endif
		children.threads.reserve(concurrency > 0 ? concurrency - 1 : 0);
        for (unsigned i = 1; i < concurrency; ++i) {
            try {
                children.threads.emplace_back([&children, &pool] {
                    children.start.wait();
                    RunBatchChild(&pool);
                });
            } catch (const std::system_error&) { break; }
#if defined(_WIN64)
            if (processorGroups.size() > 1) {
                const GROUP_AFFINITY& desired = processorGroups[i % processorGroups.size()];
                if (::SetThreadGroupAffinity(children.threads.back().native_handle(), &desired, nullptr))
                    ++groupAssigned;
            }
#endif
        }
#if defined(_WIN64)
		if (concurrency > 1 && processorGroups.size() > 1) {
			std::wstring cpuGroupStatus;
			cpuGroupStatus = forensic::Format(
				L"CPU groups: %u available, affinity assigned to %u of %u child workers",
				static_cast<unsigned>(processorGroups.size()), groupAssigned,
				static_cast<unsigned>(children.threads.size()));
			PostBatchProgress(job->observer, 0, pool.total, cpuGroupStatus,
				false, true);
		}
#endif
		pool.startedWorkers = pool.total ?
			1u + static_cast<unsigned>(children.threads.size()) : 0u;
		std::wstring initialStatus;
		initialStatus = forensic::Format(L"Batch workers: requested %u, started %u, input files %u",
			requestedWorkers, pool.startedWorkers,
			pool.total);
		PostBatchProgress(job->observer, 0, pool.total, initialStatus, false, true);
        children.Release();
		RunBatchChild(&pool);
		children.Join();
        // All writers have joined, including Stop. Report final write and
        // close failures before computing the batch verdict.
        if (pool.resourceJournal) {
            const int flushed=std::fflush(pool.resourceJournal);
            const int closed=std::fclose(pool.resourceJournal);
            pool.resourceJournal=nullptr;
            if ((flushed || closed) && !pool.resourceJournalFailed) {
                pool.resourceJournalFailed=true;
                ++pool.failures;
            }
        }
		const unsigned completedSummaryFiles = pool.finished.load();
        result.inputFiles = pool.total;
        result.completedFiles = completedSummaryFiles;
        result.validation = pool.validation.Statistics();
        result.startedWorkers = pool.startedWorkers;
		stopped = job->stopRequested && job->stopRequested->load();
		FinishBatchManifest(pool, stopped,
			modernjpeg::ElapsedMilliseconds(batchStart));
		if (stopped) {
			success = false;
			error = forensic::Format(L"Stopped by user after %u of %u input files. Existing exports and reports were preserved.",
				pool.finished.load(), pool.total);
			PostBatchProgress(job->observer, pool.finished.load(), pool.total,
				error, false, true);
		}
		std::wstring performanceSummary;
		performanceSummary = forensic::Format(
			L"Batch summary: wall %.2f s, thread CPU %.2f s, catalog %.2f s; worker stages: carver %.2f s, legacy %.2f s, integrity %.2f s, repair %.2f s; files %u, modern JPEG %u, legacy JPEG %u, repaired %u",
			modernjpeg::ElapsedMilliseconds(batchStart) / 1000.0,
			pool.measuredCpuMs / 1000.0, catalogMs / 1000.0,
			pool.modernMs / 1000.0, pool.legacyMs / 1000.0,
			pool.integrityMs / 1000.0, pool.repairMs / 1000.0,
			pool.measuredFiles, pool.modernExtracted, pool.legacyExtracted,
			pool.measuredRepaired);
		PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
			performanceSummary, false, true);
		std::wstring carverStageSummary;
		carverStageSummary = forensic::Format(
			L"Batch stages (sum across workers): index %.2f s, PNG %.2f s, WebP %.2f s, TIFF/DNG %.2f s, RAW %.2f s, HEIF/AVIF %.2f s, extra %.2f s",
			pool.indexMs / 1000.0, pool.pngMs / 1000.0,
			pool.webpMs / 1000.0, pool.tiffMs / 1000.0,
			pool.rawMs / 1000.0, pool.heifMs / 1000.0,
			pool.extraMs / 1000.0);
		PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
			carverStageSummary, false, true);
        if (job->autoRepair || job->repairExisting) {
            const auto post=[&](const std::wstring& line) {
                PostBatchProgress(job->observer, completedSummaryFiles, pool.total, line, false, true);
            };
            if (job->autoRepair) post(forensic::Format(
                L"Integrity by format (worker seconds): JPEG %.3f, PNG/APNG %.3f, WebP %.3f, TIFF/DNG %.3f, RAW %.3f, HEIF/AVIF %.3f, extra %.3f",
                pool.jpegIntegrityMs/1000, pool.pngIntegrityMs/1000, pool.webpIntegrityMs/1000,
                pool.tiffIntegrityMs/1000, pool.rawIntegrityMs/1000, pool.heifIntegrityMs/1000,
                pool.extraIntegrityMs/1000));
            const auto& t=pool.repairTimes;
            post(forensic::Format(
                L"Repair by format (worker seconds): JPEG %.3f, PNG/APNG %.3f, WebP %.3f, TIFF/DNG %.3f, RAW %.3f, HEIF/AVIF %.3f, extra %.3f",
                t.jpeg/1000, t.png/1000, t.webp/1000, t.tiff/1000, t.raw/1000, t.heif/1000, t.extra/1000));
            if (t.png>0) post(forensic::Format(
                L"PNG repair (worker seconds): prepare %.4f, verify %.4f, publish %.4f",
                t.stagePng/1000, t.verifyPng/1000, t.publishPng/1000));
            const auto& m=pool.decoderMetrics;
            post(forensic::Format(
                L"Decoder queue: %I64u waits, %.3f worker seconds. Larger profile rereads: %I64u files, %I64u bytes.",
                static_cast<unsigned long long>(m.waits), static_cast<double>(m.waitNs)/1e9,
                static_cast<unsigned long long>(m.profileReads), static_cast<unsigned long long>(m.profileBytes)));
            post(forensic::Format(
                L"Decoder reservations: %I64u total, %I64u exclusive. Exclusive requests waited %.3f worker seconds.",
                static_cast<unsigned long long>(m.grants), static_cast<unsigned long long>(m.exclusive),
                static_cast<double>(m.exclusiveWaitNs)/1e9));
            post(forensic::Format(
                L"Decoder waits by format (worker seconds): JPEG %.3f, PNG/APNG %.3f, WebP %.3f, DIB/ICO %.3f. Exact JPEG reuses %I64u",
                static_cast<double>(m.jpegWaitNs)/1e9,static_cast<double>(m.pngWaitNs)/1e9,
                static_cast<double>(m.webpWaitNs)/1e9,static_cast<double>(m.resourceWaitNs)/1e9,
                static_cast<unsigned long long>(m.jpegReuses)));
            post(forensic::Format(
                L"JPEG integrity reuse: above 2 MiB %I64u, exact bytes %I64u, comparison misses %I64u, full decoder calls %I64u",
                static_cast<unsigned long long>(m.jpegLargeReuses),static_cast<unsigned long long>(m.jpegReusedBytes),
                static_cast<unsigned long long>(m.jpegCompareMisses),static_cast<unsigned long long>(m.jpegDecodes)));
        }
		if (!job->repairExisting) {
			std::wstring exportLimitSummary;
			exportLimitSummary = forensic::Format(
				L"Export size range: minimum %I64u bytes, maximum %I64u bytes (0=unlimited); skipped outside range: modern JPEG %I64u, legacy JPEG %I64u, other images %I64u, repaired copies %I64u",
				static_cast<unsigned long long>(job->minExportBytes),
				static_cast<unsigned long long>(job->maxExportBytes),
				static_cast<unsigned long long>(pool.jpegSizeSkippedModern.load()),
				static_cast<unsigned long long>(pool.jpegSizeSkippedLegacy.load()),
				static_cast<unsigned long long>(pool.otherSizeSkipped.load()),
				static_cast<unsigned long long>(pool.repairedSizeSkipped.load()));
			PostBatchProgress(job->observer, pool.finished.load(), pool.total,
				exportLimitSummary, false, true);
		}
        if(!pool.videoFormats.empty()) {
            std::wstring summary;
            summary = forensic::Format(L"Video: streams %I64u, parts %I64u, exact copies reused %I64u; minimum %I64u bytes, maximum part %I64u bytes; skipped outside range %I64u. Parts: VIDEO/video_parts.tsv",
                pool.videoStreams.load(),pool.videoParts.load(),pool.videoReused.load(),job->videoMinBytes,job->videoMaxBytes,pool.videoSkipped.load());
            PostBatchProgress(job->observer,completedSummaryFiles,pool.total,summary,false,true);
        }
		std::wstring legacyDetailSummary;
		legacyDetailSummary = forensic::Format(
			L"Legacy stages (sum of workers): initial %.2f s, signature search %.2f s, JPEG parsing %.2f s, export %.2f s, log %.2f s; non-FF bytes skipped in exact signature search %I64u",
			pool.legacyInitialMs / 1000.0, pool.legacySearchMs / 1000.0,
			pool.legacyParseMs / 1000.0, pool.legacyExportMs / 1000.0,
			pool.legacyLogMs / 1000.0, pool.legacySignatureSkipBytes);
		PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
			legacyDetailSummary, false, true);
		if (!job->repairExisting) {
			std::wstring unifiedSummary;
			unifiedSummary = forensic::Format(
				L"Adaptive signature engine: indexed %u, direct-scan bypass %u, full-scan error fallback %u",
				pool.unifiedScanned.load(), pool.unifiedBypasses.load(),
				pool.unifiedFallbacks.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				unifiedSummary, false, true);
		}
		if (pool.extractPng || pool.extractApng) {
			std::wstring summary;
			summary = forensic::Format(L"PNG/APNG: PNG %u, APNG %u, deep checked %u, repaired copies %u",
				pool.pngExtracted.load(), pool.apngExtracted.load(),
				pool.pngChecked.load(), pool.pngRepaired.load());
            const unsigned partial=pool.salvagedPng.load();
            const unsigned unverified=pool.unverifiedPng.load();
            if (partial || unverified) {
                summary+=forensic::Format(L", partial copies retained %u",partial);
                if (unverified) summary+=forensic::Format(L", unverified copies retained %u",unverified);
                summary+=forensic::Format(L", total PNG/APNG copies saved %u",pool.pngRepaired.load()+partial+unverified);
            }
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (pool.extractWebp) {
			std::wstring summary;
			summary = forensic::Format(L"WebP: extracted %u, animated %u, deep checked %u, repaired copies %u",
				pool.webpExtracted.load(), pool.webpAnimated.load(),
				pool.webpChecked.load(), pool.webpRepaired.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (pool.extractTiff || pool.extractDng) {
			std::wstring summary;
			summary = forensic::Format(L"TIFF/DNG: TIFF %u, DNG %u, deep checked %u, repaired copies %u",
				pool.tiffExtracted.load(), pool.dngExtracted.load(),
				pool.tiffChecked.load(), pool.tiffRepaired.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.rawFormats.empty()) {
			std::wstring summary;
			summary = forensic::Format(L"Camera RAW: extracted %u, deep checked %u, repaired copies %u",
				pool.rawExtracted.load(), pool.rawChecked.load(),
				pool.rawRepaired.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.heifFormats.empty()) {
			std::wstring summary;
			summary = forensic::Format(L"HEIC/HEIF/AVIF: extracted %u, deep checked %u, repaired copies %u",
				pool.heifExtracted.load(), pool.heifChecked.load(),
				pool.heifRepaired.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.extraFormats.empty()) {
			std::wstring summary;
			summary = forensic::Format(L"GIF/BMP/PSD/JPEG2000/JXL: extracted %u, checked %u, repaired copies %u",
				pool.extraExtracted.load(), pool.extraChecked.load(),
				pool.extraRepaired.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total,
				summary, false, true);
		}
        if (pool.unverifiedPng || pool.unverifiedWebp || pool.unverifiedGif || pool.unverifiedBmp) {
            PostBatchProgress(job->observer,completedSummaryFiles,pool.total,forensic::Format(
                L"Unverified copies retained: PNG %u, WebP %u, GIF %u, BMP %u. Whole-file verification failed.",
                pool.unverifiedPng.load(),pool.unverifiedWebp.load(),pool.unverifiedGif.load(),
                pool.unverifiedBmp.load()),false,true);
        }
        if (pool.webpPartial || pool.gifPartial || pool.dibCount || pool.iconCount) {
            PostBatchProgress(job->observer,completedSummaryFiles,pool.total,forensic::Format(
                L"Review copies: WebP %u, GIF %u. Verified Windows resources: DIB %u, ICO %u, exact duplicates reused %u",
                pool.webpPartial.load(),pool.gifPartial.load(),pool.dibCount.load(),pool.iconCount.load(),
                pool.resourceDuplicates.load()),false,true);
        }
		if (job->repairExisting || job->autoRepair) {
			std::wstring summary;
			summary = forensic::Format(L"%s: inspected %u, verified recovered copies %u, discarded candidates %u",
				job->repairExisting ? L"JPEG Repair" : L"JPEG Automatic Repair",
				pool.repairAttempted.load(), pool.repairSaved.load(),
				pool.repairRejected.load());
            const unsigned retained=pool.unverifiedCopies.load();
            const unsigned partial=pool.salvagedJpeg.load();
            if (retained || partial) {
                summary+=forensic::Format(L", partial copies retained %u, unverified copies retained %u, total JPEG copies saved %u",
                    partial, retained, pool.repairSaved.load()+partial+retained);
            }
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total, summary, false, true);
		}
		if (job->autoRepair) {
			std::wstring summary;
			summary = forensic::Format(L"JPEG Integrity Analysis: checked %u, decoder OK %u, review %u",
				pool.integrityChecked.load(), pool.integrityPassed.load(),
				pool.integrityChecked.load() - pool.integrityPassed.load());
			PostBatchProgress(job->observer, completedSummaryFiles, pool.total, summary, false, true);
		}
        if (pool.salvagedJpeg.load() || pool.salvagedPng.load()) {
            const auto summary=forensic::Format(
                L"Damaged copies retained for review: JPEG %u, PNG/APNG %u. Whole-file verification failed.",
                pool.salvagedJpeg.load(),pool.salvagedPng.load());
            PostBatchProgress(job->observer, completedSummaryFiles, pool.total, summary, false, true);
        }
        if (pool.jpeg2000Duplicates.load()) {
            std::wstring details;
            details = forensic::Format(L"JPEG 2000 exact duplicate copies reused: %I64u (all locations in jpeg2000_occurrences.tsv)",
                static_cast<unsigned long long>(pool.jpeg2000Duplicates.load()));
            PostBatchProgress(job->observer, completedSummaryFiles, pool.total, details, false, true);
        }
		result.errors = pool.failures.load();
        if (pool.failures.load()) {
			success = false;
			std::wstring failureMessage;
			failureMessage = forensic::Format(L"%u files had recovery or analysis errors. See batch status.",
				pool.failures.load());
			if (stopped)
				error += L" " + failureMessage;
			else
				error = failureMessage;
		}
	}  catch (const std::exception& ex) {
		error = Wide(ex.what());
		success = false;
	} catch (...) {
		error = L"Unexpected error during batch processing";
		success = false;
	}

    result.completion = stopped ? BatchCompletion::stopped :
        (success ? BatchCompletion::completed : BatchCompletion::failed);
    result.error = std::move(error);
    return result;
}

} // namespace


BatchResult RunBatch(const BatchRequest& request, const Configuration& configuration,
    const forensic::SignatureDatabase& signatures,
    const std::atomic<bool>* stopRequested, BatchObserver observer) {
#if !defined(_WIN32)
    // The port preserves Win32 path, enumeration and decoder fallback rules.
    // A portable compile is useful evidence, but must not claim production
    // Batch parity on a different platform or silently omit OS decoders.
    (void)request; (void)configuration; (void)signatures;
    (void)stopRequested; (void)observer;
    BatchResult unavailable;
    unavailable.completion = BatchCompletion::platform_unavailable;
    unavailable.error = L"Production Batch requires native Windows qualification";
    return unavailable;
#else
    if (request.inputDirectory.empty() || request.logDirectory.empty() ||
        request.extractDirectory.empty() || request.formats.empty() ||
        (request.maxExportBytes && request.minExportBytes > request.maxExportBytes) ||
        (request.videoMaxBytes && request.videoMinBytes > request.videoMaxBytes)) {
        BatchResult invalid;
        invalid.error = L"Invalid Batch directory, format selection or export size range";
        return invalid;
    }
    BatchWorkerContext context;
    static_cast<BatchRequest&>(context) = request;
    context.stopRequested = stopRequested;
    context.configuration = configuration;
    context.signatures = &signatures;
    context.observer = observer;
    return ExecuteBatch(context);
#endif
}
} // namespace jpegsnoop::app
