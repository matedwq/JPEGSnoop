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

#include "Configuration.h"
#include <stdexcept>
#include <utility>

namespace jpegsnoop::app {
Configuration::Configuration(ConfigurationServices services) : services_(std::move(services))
{

	// Debug log
	strDebugLogFname = L".\\JPEGsnoop-debug.log";
	bDebugLogEnable = false;

	// Default to showing message dialogs
	bInteractive = true;

	// Command-line modes
	bGuiMode = true;
	bCmdLineOpenEn = false;
	strCmdLineOpenFname = L"";
	bCmdLineOutputEn = false;	// No output file specified
	strCmdLineOutputFname = L"";
	bCmdLineBatchEn = false;
	strCmdLineBatchDirName = L"";
	bCmdLineBatchRec = false;
	bCmdLineExtractEn = false;
	bCmdLineExtractDhtAvi = false;
	bCmdLineBatchSrch = false;
	bCmdLineDoneMsg = false;

	eCmdLineOffset = OffsetMode::start;
	nCmdLineOffsetPos = 0;

	bCmdLineHelp = false;

	nPosStart = 0;

	// --------------------------------
	// Registry settings
	bDirty = false;			// Have the registry options been dirtied?
	bEulaAccepted = false;
	bUpdateAuto = false;	// The legacy update endpoint is no longer used.
	nUpdateAutoDays = 14;		// Check every 14 days
	strUpdateLastChk = L"";
	strDbDir = L"";
	bReprocessAuto = false;
	bDecodeScanImg = true;
	bDecodeScanImgAc = false;		// Coach message will be shown just in case
	bSigSearch = true;

	bOutputScanDump = false;		// Print snippet of scan data
	bOutputDHTexpand = false;		// Print expanded huffman tables
	bDecodeMaker = false;
	bDumpHistoY = false;

	// Difference in performance: 1dsmk2 image:
	// Performance boost ~ 25%
	bHistoEn = false;				// Histogram & clipping stats enabled?

	bStatClipEn = false;			// UNUSED: Enable Scan Decode clip stats?

	bDbSubmitNet = false;			// Online signature submission removed from settings.

	bExifHideUnknown = true;		// Default to hiding unknown EXIF tags
	bRelaxedParsing = false;		// Normal parsing stops on bad marker

	nErrMaxDecodeScan = 20;

	strBatchLastInput = L"C:\\";			// Default batch processing directory (input)
	strBatchLastOutput = L"C:\\";		// Default batch processing directory (output)
	strBatchExtractOutput = L"C:\\";
	strBatchRecoverFormats = L"*";
	nBatchWorkers = 1;
	nBatchExportLimitMb = 200;
	nBatchMinExportValue = 2048;
	nBatchMinExportUnit = 0;
	nBatchMaxExportValue = 200;
	nBatchMaxExportUnit = 2;
    nBatchVideoMinValue=2048;nBatchVideoMinUnit=0;
    nBatchVideoMaxValue=20;nBatchVideoMaxUnit=3;
	bBatchAutoRepair = false;
	strBatchExtensions = L".jpg,.jpeg";	// Default batch extension list

	bDecodeColorConvert = true;		// Perform color convert after scan decode

	// Reset coach message flags
	CoachReset();

	// Reset the current filename
	strCurFname = L"";

    bIsWindowsNTorLater = true;
    bIsWindowsXPorLater = true;
}


void Configuration::RegistryLoad()
{
    std::wstring value;
    if (ReadConfigString(L"General\\UserDbPath", value) == false || value == L"???") {
        strDbDir = GetDefaultDbDir();
        bDirty = true;
    } else {
        strDbDir = value.c_str();
    }

    if (ReadConfigString(L"General\\UpdateLastChk", value) == false || value == L"???") {
        strUpdateLastChk = CurrentDate();
        bDirty = true;
    } else {
        strUpdateLastChk = value.c_str();
    }

//	RegistryLoadStr( L"General\\UserDbPath",     "???", strDbDir);
	RegistryLoadBool(L"General\\UpdateAuto",     999,   bUpdateAuto);
	RegistryLoadUint(L"General\\UpdateAutoDays", 999,   nUpdateAutoDays);
//	RegistryLoadStr( L"General\\UpdateLastChk",  "???", strUpdateLastChk);
	RegistryLoadBool(L"General\\EulaAccepted",   999,   bEulaAccepted);
	RegistryLoadBool(L"General\\ReprocessAuto",  999,   bReprocessAuto);
	RegistryLoadBool(L"General\\SigSearch",      999,   bSigSearch);
	RegistryLoadBool(L"General\\DecScanImg",     999,   bDecodeScanImg);
	RegistryLoadBool(L"General\\DecScanImgAc",   999,   bDecodeScanImgAc);

	RegistryLoadBool(L"General\\DumpScan",       999,   bOutputScanDump);
	RegistryLoadBool(L"General\\DumpDHTExpand",  999,   bOutputDHTexpand);
	RegistryLoadBool(L"General\\DecMaker",       999,   bDecodeMaker);
	RegistryLoadBool(L"General\\DumpHistoY",     999,   bDumpHistoY);
//	RegistryLoadBool(L"General\\DecScanClip",    999,   bStatClipEn);
	RegistryLoadBool(L"General\\DecScanHisto",   999,   bHistoEn);

	RegistryLoadBool(L"General\\DbSubmitNet",    999,   bDbSubmitNet);
	RegistryLoadBool(L"General\\ExifHideUnk",    999,   bExifHideUnknown);
	RegistryLoadBool(L"General\\RelaxedParsing", 999,   bRelaxedParsing);

	RegistryLoadUint(L"Report\\ErrMaxDecodeScan", 999,  nErrMaxDecodeScan);

	RegistryLoadStr( L"General\\BatchLastInput",  L"", strBatchLastInput);
	RegistryLoadStr( L"General\\BatchLastOutput", L"", strBatchLastOutput);
	RegistryLoadStr( L"General\\BatchExtractOutput", L"C:\\", strBatchExtractOutput);
	RegistryLoadStr( L"General\\BatchRecoverFormats", L"*", strBatchRecoverFormats);
	// New key resets the 1.8.1/1.8.2 saved default of four workers once.
	// Future selections still persist under this key normally.
	RegistryLoadUint(L"General\\BatchWorkersV2", 1, nBatchWorkers);
	if (nBatchWorkers < 1 || nBatchWorkers > 128) nBatchWorkers = 1;
	// The 1.8.6.5.1 JPG-only preference becomes the default for every format.
	RegistryLoadUint(L"General\\BatchJpegExportLimitMb", 200, nBatchExportLimitMb);
	RegistryLoadUint(L"General\\BatchExportLimitMb", nBatchExportLimitMb, nBatchExportLimitMb);
	if (nBatchExportLimitMb > 1048576) nBatchExportLimitMb = 200;
	// Preserve the old saved MiB maximum on upgrade. New keys are independent
	// so switching a display unit never silently multiplies an old setting.
	RegistryLoadUint(L"General\\BatchMinExportValue", 2048, nBatchMinExportValue);
	RegistryLoadUint(L"General\\BatchMinExportUnit", 0, nBatchMinExportUnit);
    // A missing/invalid maximum inherits the legacy MiB value as a pair.
    // A present value, including zero or the legacy value itself, is explicit.
    std::uint32_t maxValue = 0;
    nBatchMaxExportUnit = 2;
    if (ReadConfigDword(L"General\\BatchMaxExportValue", maxValue) == true) {
        nBatchMaxExportValue = maxValue;
        RegistryLoadUint(L"General\\BatchMaxExportUnit", 2, nBatchMaxExportUnit);
    } else {
        nBatchMaxExportValue = nBatchExportLimitMb;
    }
	if (nBatchMinExportUnit > 3) nBatchMinExportUnit = 0;
	if (nBatchMaxExportUnit > 3) nBatchMaxExportUnit = 2;
    RegistryLoadUint(L"General\\BatchVideoMinValue",2048,nBatchVideoMinValue);
    RegistryLoadUint(L"General\\BatchVideoMinUnit",0,nBatchVideoMinUnit);
    RegistryLoadUint(L"General\\BatchVideoMaxValue",20,nBatchVideoMaxValue);
    RegistryLoadUint(L"General\\BatchVideoMaxUnit",3,nBatchVideoMaxUnit);
    if(nBatchVideoMinUnit>3)nBatchVideoMinUnit=0;
    if(nBatchVideoMaxUnit>3)nBatchVideoMaxUnit=3;
	// Independent key: a saved 1.8.5 Deep-analysis preference must NOT
	// silently enable the new automatic repair feature after an upgrade.
	RegistryLoadBool(L"General\\BatchAutoRepair", 0, bBatchAutoRepair);
	RegistryLoadStr( L"General\\BatchExtensions", L"", strBatchExtensions);

	RegistryLoadBool(L"Coach\\ReprocessAuto",    999,   bCoachReprocessAuto);
	RegistryLoadBool(L"Coach\\DecodeIdct",       999,   bCoachDecodeIdct);

	// Deprecated Registry strings
	// FIXME: Later on, decide if we should delete deprecated strings if found
	// "General\\ScanImgDec"
	// "General\\ScanImgDecDef"
	// "General\\ScanPreviewDef"
	// "General\\SigSearchAuto"
}

void Configuration::RegistryStore()
{
	// If no changes made, skip
	if (!bDirty) {
		return;
	}

	RegistryStoreStr(  L"General\\UserDbPath",     strDbDir);
	RegistryStoreBool( L"General\\UpdateAuto",     bUpdateAuto);
	RegistryStoreUint( L"General\\UpdateAutoDays", nUpdateAutoDays);
	RegistryStoreStr(  L"General\\UpdateLastChk",  strUpdateLastChk);
	RegistryStoreBool( L"General\\EulaAccepted",   bEulaAccepted);
	RegistryStoreBool( L"General\\ReprocessAuto",  bReprocessAuto);
	RegistryStoreBool( L"General\\SigSearch",      bSigSearch);
	RegistryStoreBool( L"General\\DecScanImg",     bDecodeScanImg);
	RegistryStoreBool( L"General\\DecScanImgAc",   bDecodeScanImgAc);

	RegistryStoreBool( L"General\\DumpScan",       bOutputScanDump);
	RegistryStoreBool( L"General\\DumpDHTExpand",  bOutputDHTexpand);
	RegistryStoreBool( L"General\\DecMaker",       bDecodeMaker);
	RegistryStoreBool( L"General\\DumpHistoY",     bDumpHistoY);
	RegistryStoreBool( L"General\\DecScanHisto",   bHistoEn);

	RegistryStoreBool( L"General\\DbSubmitNet",    bDbSubmitNet);
	RegistryStoreBool( L"General\\ExifHideUnk",    bExifHideUnknown);
	RegistryStoreBool( L"General\\RelaxedParsing", bRelaxedParsing);

	RegistryStoreUint( L"Report\\ErrMaxDecodeScan", nErrMaxDecodeScan);

	RegistryStoreStr( L"General\\BatchLastInput",  strBatchLastInput);
	RegistryStoreStr( L"General\\BatchLastOutput", strBatchLastOutput);
	RegistryStoreStr( L"General\\BatchExtractOutput", strBatchExtractOutput);
	RegistryStoreStr( L"General\\BatchRecoverFormats", strBatchRecoverFormats);
	RegistryStoreUint(L"General\\BatchWorkersV2", nBatchWorkers);
	RegistryStoreUint(L"General\\BatchExportLimitMb", nBatchExportLimitMb);
	RegistryStoreUint(L"General\\BatchMinExportValue", nBatchMinExportValue);
	RegistryStoreUint(L"General\\BatchMinExportUnit", nBatchMinExportUnit);
	RegistryStoreUint(L"General\\BatchMaxExportValue", nBatchMaxExportValue);
	RegistryStoreUint(L"General\\BatchMaxExportUnit", nBatchMaxExportUnit);
    RegistryStoreUint(L"General\\BatchVideoMinValue",nBatchVideoMinValue);
    RegistryStoreUint(L"General\\BatchVideoMinUnit",nBatchVideoMinUnit);
    RegistryStoreUint(L"General\\BatchVideoMaxValue",nBatchVideoMaxValue);
    RegistryStoreUint(L"General\\BatchVideoMaxUnit",nBatchVideoMaxUnit);
	RegistryStoreBool(L"General\\BatchAutoRepair", bBatchAutoRepair);
	RegistryStoreStr( L"General\\BatchExtensions", strBatchExtensions);

	RegistryStoreBool( L"Coach\\ReprocessAuto",    bCoachReprocessAuto);
	RegistryStoreBool( L"Coach\\DecodeIdct",       bCoachDecodeIdct);

	// Registry entries are no longer dirty
	bDirty = false;

}

void Configuration::RegistryLoadStr(std::wstring strKey,std::wstring strDefault,std::wstring &strSetting)
{
    std::wstring value;
    if (ReadConfigString(strKey, value) == true && value != strDefault.c_str())
        strSetting = value.c_str();
}

void Configuration::RegistryLoadBool(std::wstring strKey,unsigned nDefault,bool &bSetting)
{
    std::uint32_t value = 0;
    if (ReadConfigDword(strKey, value) == true && value != nDefault)
        bSetting = value != 0;
}

void Configuration::RegistryLoadUint(std::wstring strKey,unsigned nDefault,unsigned &nSetting)
{
    std::uint32_t value = 0;
    if (ReadConfigDword(strKey, value) == true && value != nDefault)
        nSetting = value;
}

void Configuration::CoachReset()
{
	// Enable all coach messages
	bCoachReprocessAuto = true;
	bCoachDecodeIdct = true;

	Dirty();
}
namespace {
void require_service(bool present) {
    if (!present) throw std::logic_error("configuration environment callback is missing");
}
}
bool Configuration::ReadConfigDword(std::wstring_view key, std::uint32_t& result) const {
    return services_.readNumber && services_.readNumber(key, result);
}
bool Configuration::ReadConfigString(std::wstring_view key, std::wstring& result) const {
    return services_.readString && services_.readString(key, result);
}
std::wstring Configuration::CurrentDate() const {
    require_service(bool(services_.currentDate));
    return services_.currentDate();
}
std::wstring Configuration::GetDefaultDbDir() const {
    require_service(bool(services_.defaultDatabaseDirectory));
    return services_.defaultDatabaseDirectory();
}
void Configuration::RegistryStoreUint(std::wstring key, unsigned setting) {
    if (services_.writeNumber) (void)services_.writeNumber(key, setting);
}
void Configuration::RegistryStoreBool(std::wstring key, bool setting) {
    RegistryStoreUint(std::move(key), setting ? 1u : 0u);
}
void Configuration::RegistryStoreStr(std::wstring key, std::wstring setting) {
    if (services_.writeString) (void)services_.writeString(key, setting);
}

} // namespace jpegsnoop::app
