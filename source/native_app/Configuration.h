// JPEGsnoop - JPEG Image Decoder & Analysis Utility
// Copyright (C) 2017 - Calvin Hass
// http://www.impulseadventure.com/photo/jpeg-snoop.html
//
//    This program is free software: you can redistribute it and/or modify
//    it under the terms of the GNU General Public License as published by
//    the Free Software Foundation, either version 2 of the License, or
//    (at your option) any later version.
//
//    This program is distributed in the hope that it will be useful,
//    but WITHOUT ANY WARRANTY; without even the implied warranty of
//    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
//    GNU General Public License for more details.
//
//    You should have received a copy of the GNU General Public License
//    along with this program.  If not, see <http://www.gnu.org/licenses/>.
//

#pragma once
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>

namespace jpegsnoop::app {

enum class OffsetMode { start, searchFirst, searchNext, position };

// A configured application owner supplies storage and environment operations.
// Keys retain their existing relative Registry names and migration semantics.
struct ConfigurationServices {
    std::function<bool(std::wstring_view, std::uint32_t&)> readNumber;
    std::function<bool(std::wstring_view, std::wstring&)> readString;
    std::function<bool(std::wstring_view, std::uint32_t)> writeNumber;
    std::function<bool(std::wstring_view, std::wstring_view)> writeString;
    std::function<std::wstring()> defaultDatabaseDirectory;
    std::function<std::wstring()> currentDate;
};

class Configuration final {
    ConfigurationServices services_;
    bool ReadConfigDword(std::wstring_view key, std::uint32_t& result) const;
    bool ReadConfigString(std::wstring_view key, std::wstring& result) const;
    std::wstring CurrentDate() const;
public:
    explicit Configuration(ConfigurationServices services = {});
    void UseDefaults() noexcept {} // The original method does not reset fields.
    void Dirty(bool mode = true) noexcept { bDirty = mode; }
    void CoachReset();
    std::wstring GetDefaultDbDir() const;
    void RegistryLoad();
    void RegistryStore();
    void RegistryLoadStr(std::wstring key, std::wstring sentinel, std::wstring& setting);
    void RegistryLoadBool(std::wstring key, unsigned sentinel, bool& setting);
    void RegistryLoadUint(std::wstring key, unsigned sentinel, unsigned& setting);
    void RegistryStoreStr(std::wstring key, std::wstring setting);
    void RegistryStoreBool(std::wstring key, bool setting);
    void RegistryStoreUint(std::wstring key, unsigned setting);
	// Interactive mode: shows message dialog box alerts
	// In non-interactive mode we suppress most alert dialogs but still
	// show them in certain circumstances:
	// - They involve an interactive user function (eg. another dialog box)
	// - They indicate a critical error
	bool		bInteractive;			// Do we want user input (interactive mode)? (ie. show message boxes)

	bool		bGuiMode;			// Do we want to show the GUI?
	bool		bCmdLineOpenEn;			// input file specified
	std::wstring		strCmdLineOpenFname;		// input filename
	bool		bCmdLineOutputEn;			// output file specified?
	std::wstring		strCmdLineOutputFname;	// output filename

	bool		bCmdLineBatchEn;			// Do we run a batch job on a directory?
	std::wstring		strCmdLineBatchDirName;	// directory path for batch job
	bool		bCmdLineBatchRec;		// recursive subdir batch operation?

	bool		bCmdLineBatchSrch;		// In batch process, perform search forward first?

	bool		bCmdLineExtractEn;		// Do we extract all JPEGs from file?
	bool		bCmdLineExtractDhtAvi;	// Do we force MotionJPEG DHT?

	bool		bCmdLineDoneMsg;		// Indicate to user when command-line operations complete?

	OffsetMode	eCmdLineOffset;		// Offset operating mode
	std::uint32_t	nCmdLineOffsetPos;	// File offset for DEC_OFFSET_POS mode

	bool		bCmdLineHelp;			// Show command list

	unsigned	nPosStart;				// Starting decode file offset

	// Operating system
    bool		bIsWindowsNTorLater;
    bool		bIsWindowsXPorLater;

	// Registry Configuration options
	bool		bDirty;					// Registry entry options dirtied?
	bool		bEulaAccepted;			// Accepted the EULA?
	bool		bUpdateAuto;			// Automatically check for updates
	unsigned	nUpdateAutoDays;		// How many days between checks
	std::wstring		strDbDir;				// Directory for User DB
	std::wstring		strUpdateLastChk;		// When last checked for updates
	bool		bReprocessAuto;			// Auto reprocess file when option change
	bool		bSigSearch;				// Automatically search for comp signatures
	bool		bDecodeScanImg;			// Scan image decode enabled
	bool		bDecodeScanImgAc;		// When scan image decode, do full AC
	bool		bOutputScanDump;		// Do we dump a portion of scan data?
	bool		bOutputDHTexpand;
	bool		bDecodeMaker;
	bool		bHistoEn;				// Histogram calcs enabled?
	bool		bStatClipEn;			// Enable scan decode clip stats?
	bool		bDumpHistoY;			// Dump full Y DC Histogram
	bool		bDbSubmitNet;			// Submit new entries to net?
	bool		bExifHideUnknown;		// Hide unknown exif tags?
	bool		bRelaxedParsing;		// Proceed despite bad marker / format?

	unsigned	nErrMaxDecodeScan;		// Max # errs to show in scan decode

	std::wstring		strBatchLastInput;		// Last batch process input directory
	std::wstring		strBatchLastOutput;		// Last batch process output directory
	std::wstring		strBatchExtractOutput;	// Separate recovery destination
	std::wstring		strBatchRecoverFormats;	// '*' or selected image extensions
	unsigned		nBatchWorkers;			// Worker count for the modern carving engine
	unsigned		nBatchExportLimitMb;	// Shared format limit; 0 = unlimited, default 200 MiB
	unsigned		nBatchMinExportValue;	// Default 2048 bytes
	unsigned		nBatchMinExportUnit;	// 0=B, 1=KiB, 2=MiB, 3=GiB
	unsigned		nBatchMaxExportValue;	// Default 200 MiB
	unsigned		nBatchMaxExportUnit;	// 0=B, 1=KiB, 2=MiB, 3=GiB
    unsigned nBatchVideoMinValue, nBatchVideoMinUnit, nBatchVideoMaxValue, nBatchVideoMaxUnit;
	bool		bBatchAutoRepair;	// Check and attempt repair of every exported JPEG
	std::wstring		strBatchExtensions;		// Extension list for batch processing (eg. ".jpg,.jpeg")

	bool		bCoachReprocessAuto;	// Coach msg: Need to reprocess or change to auto
	bool		bCoachDecodeIdct;		// Coach msg: Warn about slow AC decode / lowres DC

	// Extra config (not in registry)
	bool		bDecodeColorConvert;	// Do we do color convert after scan decode?

	// Temporary status (not saved)
	std::wstring		strCurFname;			// Current filename (Debug use only)

    bool bDebugLogEnable = false;
    std::wstring strDebugLogFname;
};
} // namespace jpegsnoop::app
