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

#include "stdafx.h"
#include "JPEGsnoopCore.h"

// For glb_pDocLog
#include "JPEGsnoop.h"

CJPEGsnoopCore::CJPEGsnoopCore(void)
{
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Begin"));
	// Initialize processing classes

	// Save a local copy of the config struct pointer
	m_pAppConfig = DecoderConfig();

	// Ensure the local log isn't linked to a CDocument
	glb_pDocLog->SetDoc(NULL);
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Checkpoint 1"));

	// Allocate the file window buffer
	m_pWBuf = new CwindowBuf();
	if (!m_pWBuf) {
		AfxMessageBox(_T("ERROR: Not enough memory for File Buffer"));
		exit(1);
	}
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Checkpoint 2"));

	// Allocate the JPEG decoder
	m_pImgDec = new CimgDecode(glb_pDocLog,m_pWBuf);
	if (!m_pWBuf) {
		AfxMessageBox(_T("ERROR: Not enough memory for Image Decoder"));
		exit(1);
	}
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Checkpoint 3"));

	m_pJfifDec = new CjfifDecode(glb_pDocLog,m_pWBuf,m_pImgDec);
	if (!m_pWBuf) {
		AfxMessageBox(_T("ERROR: Not enough memory for JFIF Decoder"));
		exit(1);
	}
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Checkpoint 4"));


    // Reset all members
	Reset();

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() Checkpoint 5"));

	// Start in quick mode
#ifdef QUICKLOG
	glb_pDocLog->SetQuickMode(true);
#else
	glb_pDocLog->SetQuickMode(false);
#endif


	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopCore::CJPEGsnoopCore() End"));
}


CJPEGsnoopCore::~CJPEGsnoopCore(void)
{
	if (m_pJfifDec != NULL)
	{
		delete m_pJfifDec;
		m_pJfifDec = NULL;
	}

	if (m_pWBuf != NULL) {
		delete m_pWBuf;
		m_pWBuf = NULL;
	}

	if (m_pImgDec != NULL) {
		delete m_pImgDec;
		m_pImgDec = NULL;
	}

}

// Reset all state
void CJPEGsnoopCore::Reset()
{
	// Reset all members
	m_pFile = NULL;
	m_lFileSize = 0L;
	m_strPathName = _T("");

	// No log data available until we open & process a file
	m_bFileOpened = false;
	m_bFileAnalyzed = false;

	// FIXME: Should we be calling Reset on the JfifDecoder, ImgDecoder and WBuf?

	// Indicate to JFIF ProcessFile() that document has changed
	// and that the scan decode needs to be redone if it
	// is to be displayed.
	m_pJfifDec->ImgSrcChanged();

	// Clean up the quick log
	glb_pDocLog->Clear();

}

void CJPEGsnoopCore::SetStatusBar(CStatusBar* pStatBar)
{
	// Save a copy of the status bar
	//xxx m_pStatBar = pStatBar;

	// Now update the JFIF decoder and Image Decoder with the
	// revised status bar pointer (or NULL)
	m_pJfifDec->SetStatusBar(pStatBar);
	m_pImgDec->SetStatusBar(pStatBar);
}

//
// Has a file been analyzed previously?
// - This indicator is used extensively in the CJPEGsnoopDoc
//   to determine whether menu items are enabled or not
//
BOOL CJPEGsnoopCore::IsAnalyzed()
{
	return m_bFileAnalyzed;
}

// Open the file named in m_strPathName
// - Close / cleanup if another file was already open
//
// INPUT:
// - strFname		= File to open
//
// POST:
// - m_pFile
// - m_lFileSize
// - m_pWBuf loaded
//
// RETURN:
// - Indicates if file open was successful
//
namespace {
class CBoundedRecoveryFile : public CFile {
    ULONGLONG m_base;
    ULONGLONG m_bytes;
public:
    CBoundedRecoveryFile(const CString& path, ULONGLONG base, ULONGLONG bytes)
        : CFile(path, CFile::modeRead | CFile::typeBinary | CFile::shareDenyNone),
          m_base(base), m_bytes(bytes) {
        const ULONGLONG available = CFile::GetLength();
        if (base > available || bytes > available - base)
            AfxThrowFileException(CFileException::badSeek);
        CFile::Seek(static_cast<LONGLONG>(base), CFile::begin);
    }
    ULONGLONG GetLength() const override { return m_bytes; }
    ULONGLONG GetPosition() const override { return CFile::GetPosition() - m_base; }
    UINT Read(void* target, UINT count) override {
        const ULONGLONG position = GetPosition();
        if (position >= m_bytes) return 0;
        const ULONGLONG left = m_bytes - position;
        return CFile::Read(target, left < count ? static_cast<UINT>(left) : count);
    }
    ULONGLONG Seek(LONGLONG offset, UINT from) override {
        const ULONGLONG origin = from == CFile::begin ? 0 :
            from == CFile::current ? GetPosition() :
            from == CFile::end ? m_bytes : static_cast<ULONGLONG>(-1);
        if (origin > m_bytes ||
            (offset < 0 && static_cast<ULONGLONG>(-(offset + 1)) + 1 > origin) ||
            (offset >= 0 && static_cast<ULONGLONG>(offset) > m_bytes - origin))
            AfxThrowFileException(CFileException::badSeek);
        const ULONGLONG target = offset < 0 ?
            origin - (static_cast<ULONGLONG>(-(offset + 1)) + 1) : origin + offset;
        CFile::Seek(static_cast<LONGLONG>(m_base + target), CFile::begin);
        return target;
    }
};
}

BOOL CJPEGsnoopCore::AnalyzeOpen()
{
	ASSERT(m_strPathName != _T(""));
	if (m_strPathName == _T("")) {
		// Force dialog box to show as this is a major error
		// TODO: Handle non-GUI mode
		AfxMessageBox(_T("ERROR: AnalyzeOpen() but m_strPathName empty"));
		return false;
	}

	// Clean up if a file is already open
	if (m_pFile != NULL)
	{
		// Mark previous buffer as closed
		m_pWBuf->BufFileUnset();
		m_pFile->Close();
		delete m_pFile;
		m_pFile = NULL;
		m_lFileSize = 0L;
	}

	try
	{
		// Open specified file
		// Added in shareDenyNone as this apparently helps resolve some people's troubles
		// with an error showing: Couldn't open file "Sharing Violation"
		m_pFile = m_inputViewBytes ?
			new CBoundedRecoveryFile(m_strPathName, m_inputViewStart, m_inputViewBytes) :
			new CFile(m_strPathName, CFile::modeRead | CFile::typeBinary | CFile::shareDenyNone);
	}
	catch (CFileException* e)
	{
		TCHAR strMsg[MAX_BUF_EX_ERR_MSG];
		CString strError;
		e->GetErrorMessage(strMsg,MAX_BUF_EX_ERR_MSG);
		e->Delete();
		// Note: msg includes m_strPathName
		strError.Format(_T("ERROR: Couldn't open file: [%s]"),strMsg);
		glb_pDocLog->AddLineErr(strError);
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(strError);
		m_pFile = NULL;

		return FALSE;

	}


	// Set the file size variable
	m_lFileSize = m_pFile->GetLength();

	// Don't attempt to load buffer with zero length file!
	if (m_lFileSize==0) {
		return TRUE;
	}

	// Open up the buffer
	m_pWBuf->BufFileSet(m_pFile);
	m_pWBuf->BufLoadWindow(0);

	// Mark file as opened
	m_bFileOpened = true;

	return TRUE;

}

// Close the current file
// - Invalidate the buffer
//
// POST:
// - m_bFileOpened
//
void CJPEGsnoopCore::AnalyzeClose()
{
	// Indicate no file is currently opened
	// Note that we don't clear m_bFileAnalyzed as the last
	// decoder state is still available
	m_bFileOpened = false;

	// Close the buffer window
	m_pWBuf->BufFileUnset();

	// Now that we've finished parsing the file, close it!
	if (m_pFile != NULL)
	{
		m_pFile->Close();
		delete m_pFile;
		m_pFile = NULL;
	}

	
}

// Perform the file analysis
// - Output the log header text
// - Process the current file via ProcessFile()
// - Dump the output to the log (if in QuickLog mode)
//
// PRE:
// - m_strPathname
//
// PRE:
// - m_bFileOpened
// - m_pFile
// - m_pJfifDec
// - m_pImgDec
// - m_lFileSize
// - m_pAppConfig->nPosStart	= Starting file offset for decode
//
// POST:
// - m_bFileAnalyzed
//
void CJPEGsnoopCore::AnalyzeFileDo()
{
	// Ensure file was already opened
	ASSERT(m_pFile);
	ASSERT(m_bFileOpened);

	// Reset the analyzed state in case this file is invalid (eg. zero length)
	m_bFileAnalyzed = false;

	// Start in Quick mode (probably don't care for command-line mode)
	glb_pDocLog->SetQuickMode(true);

	// Clear the document log
	glb_pDocLog->Clear();

	CString strTmp;
	glb_pDocLog->AddLine(_T(""));
	strTmp.Format(_T("JPEGsnoop %s by Calvin Hass"),VERSION_STR);
	glb_pDocLog->AddLine(strTmp);
	glb_pDocLog->AddLine(_T("  http://www.impulseadventure.com/photo/"));
	glb_pDocLog->AddLine(_T("  -------------------------------------"));
	glb_pDocLog->AddLine(_T(""));
	strTmp.Format(_T("  Filename: [%s]"),(LPCTSTR)m_strPathName);
	glb_pDocLog->AddLine(strTmp);
	strTmp.Format(_T("  Filesize: [%llu] Bytes"),m_lFileSize);
	glb_pDocLog->AddLine(strTmp);
	glb_pDocLog->AddLine(_T(""));


	// Perform the actual decoding
	if (m_lFileSize > 0xFFFFFFFFULL) {
		strTmp.Format(_T("ERROR: File too large for this version of JPEGsnoop. [Size=0x%I64X]"), m_lFileSize);
		glb_pDocLog->AddLineErr(strTmp);
	} else if (m_lFileSize == 0) {
		glb_pDocLog->AddLineErr(_T("ERROR: File length is zero, no decoding done."));
	} else {
		m_pJfifDec->ProcessFile(m_pFile);
		// Now indicate that the file has been processed
		m_bFileAnalyzed = true;
	}

}

// Analyze the current file
// - Open file
// - Analyze file
// - Close file
//
// INPUT:
// - strFname		= File to analyze
//
// PRE:
// - m_pAppConfig->nPosStart	= Starting file offset for decode
//
// RETURN:
// - Status from opening file
//
BOOL CJPEGsnoopCore::AnalyzeFile(CString strFname)
{
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::AnalyzeFile() Begin"));

	BOOL bRetVal;

	// Save the input filename
	// This filename is used later to confirm that output filename doesn't
	// match input filename when we save the log
	m_strPathName = strFname;

	// Assumes that we have set up the member vars already
	// Perform the actual processing. We have this in a routine
	// so that we can quickly recalculate the log file again
	// if an option changes.

	bRetVal = AnalyzeOpen();
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::AnalyzeFile() Checkpoint 1"));
	if (bRetVal) {
		// Only now that we have successfully opened the document
		// should be mark the flag as such. This flag is used by
		// other menu items to know whether or not the file is ready.
		AnalyzeFileDo();
		if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::AnalyzeFile() Checkpoint 2"));
	}
	AnalyzeClose();
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::AnalyzeFile() Checkpoint 3"));

	// In the last part of AnalyzeClose(), we mark the file
	// as not modified, so that we don't get prompted to save.

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::AnalyzeFile() End"));

	return bRetVal;

}

// Save the current log to text file with a simple implementation
//
// - This routine is implemented with a simple output mechanism rather
//   than leveraging CRichEditCtrl::DoSave() so that we can perform
//   this operation in command-line mode or batch mode operations.
//
// TODO: Should this be moved into CDocLog?
//
void CJPEGsnoopCore::DoLogSave(CString strLogName)
{
	CStdioFile*	pLog;

	// Open the file for output
	ASSERT(strLogName != _T(""));

	// OLD COMMENTS FOLLOW
	// This save method will only work if we were in Quick Log mode
	// where we have recorded the log to a string buffer and not
	// directly to the RichEdit
	// Note that m_bLogQuickMode is only toggled on during processing
	// so we can't check the status here (except seeing that there are no
	// lines in the array)

	// TODO: Ensure file doesn't exist and only overwrite if specified in command-line?

	// TODO: Confirm that we are not writing to the same file we opened (m_strPathName)
	ASSERT(strLogName != m_strPathName);

	try
	{
		// Open specified file
		pLog = new CStdioFile(strLogName, CFile::modeCreate| CFile::modeWrite | CFile::typeText | CFile::shareDenyNone);
	}
	catch (CFileException* e)
	{
		TCHAR msg[MAX_BUF_EX_ERR_MSG];
		CString strError;
		e->GetErrorMessage(msg,MAX_BUF_EX_ERR_MSG);
		e->Delete();
		strError.Format(_T("ERROR: Couldn't open file for write [%s]: [%s]"),
			(LPCTSTR)strLogName, (LPCTSTR)msg);
		// FIXME: Find an alternate method of signaling error in command-line mode
		AfxMessageBox(strError);
		pLog = NULL;

		return;

	}

	// Step through the current log buffer
	CString		strLine;
	COLORREF	sCol;
	unsigned nQuickLines = glb_pDocLog->GetNumLinesLocal();
	for (unsigned nLine=0;nLine<nQuickLines;nLine++)
	{
		glb_pDocLog->GetLineLogLocal(nLine,strLine,sCol);

		// NOTE: At this time, batch file processing uses an 8-bit text file output format
		// rather than the Unicode-supporting CRichEdit that is used when we manually
		// save the log file.
		//
		// If we pass extended characters to WriteString() when the CStdioFile has been
		// opened as CFile::typeText, the extended characters will terminate the lines
		// early.
		//
		// Therefore, we will convert all extended characters back to ASCII here.
		//
		// TODO: Revise this logic so that we can have more foreign-character support
		// in the batch output files.
		CW2A	strAscii(strLine);
		CString	strConv(strAscii);
		pLog->WriteString(strConv);
	}

	// Close the file
	if (pLog) {
		pLog->Close();
		delete pLog;
	}

}

// --------------------------------------------------------------------
// --- START OF BATCH PROCESSING
// --------------------------------------------------------------------

//
// Generate a list of files for a batch processing operation
//
// POST:
// - m_asBatchFiles		= Contains list of full file paths
//
void CJPEGsnoopCore::GenBatchFileList(CString strDirSrc,CString strDirDst,bool bRecSubdir,bool bExtractAll)
{
		// TODO:
		// - What is the best way to provide a "Cancel Dialog" for a
		//   recursive operation? I can easily create the cancel / progress
		//   dialog with operations that have can be single-stepped, but
		//   not ones that require accumulation on the stack.
		// - For now, just leave as-is.

		// Example code that I can use for single-stepping the operation:
		//
		// // === START
		// COperationDlg LengthyOp(this);
		// LengthyOp.SetFunctions( PrepareOperation, NextIteration, GetProgress );
		//
		// // Until-done based
		// BOOL bOk = LengthyOp.RunUntilDone( true );
		// // === END

		m_batchVisitedDirectories.clear();
		m_batchEnumerationErrors.clear();
		m_inputViewStart = m_inputViewBytes = 0;
		m_asBatchDest.RemoveAll();
		m_asBatchFiles.RemoveAll();
		m_asBatchOutputs.RemoveAll();

		// Start the batch operation
		GenBatchFileListRecurse(strDirSrc,strDirDst,_T(""),bRecSubdir,bExtractAll);

}

// Initialize one private decoder with one source file. This avoids sharing
// the mutable JPEG parser between parallel batch worker threads.
void CJPEGsnoopCore::SetBatchSingleFile(const CString& input, const CString& logFile,
	std::uint64_t viewStart, std::uint64_t viewBytes)
{
	m_inputViewStart = viewStart;
	m_inputViewBytes = viewBytes;
	m_asBatchFiles.RemoveAll();
	m_asBatchDest.RemoveAll();
	m_asBatchOutputs.RemoveAll();
	m_asBatchFiles.Add(input);
	m_asBatchOutputs.Add(logFile);
	m_asBatchDest.Add(logFile.Right(4).CompareNoCase(_T(".txt")) == 0 ?
		logFile.Left(logFile.GetLength() - 4) : logFile);
}

// Recursive routine that searches for files and folders
// Used in batch file processing mode
//
// INPUT:
// - strSrcRootName		Starting path for input files
// - strDstRootName		Starting path for output files
// - strPathName			Path (below strSrcRootName) and filename for current input file
// - bSubdirs			Flag to descend into all sub-directories
// - bExtractAll		Flag to extract all JPEG from file
//
void CJPEGsnoopCore::GenBatchFileListRecurse(CString strSrcRootName,CString strDstRootName,CString strPathName,bool bSubdirs,bool bExtractAll)
{
	// The following code snippet is based on MSDN code:
	// http://msdn.microsoft.com/en-us/library/scx99850%28VS.80%29.aspx

	CFileFind	finder;
	CString		strWildcard;
	CString		strDirName;
	CString		strSubPath;
	CString		strPath;

	// build a string with wildcards
	if (strPathName.IsEmpty()) {
		strWildcard.Format(_T("%s\\*.*"),(LPCTSTR)strSrcRootName);
	} else {
		strWildcard.Format(_T("%s\\%s\\*.*"),(LPCTSTR)strSrcRootName,(LPCTSTR)strPathName);
	}

    const CString directory = strPathName.IsEmpty() ? strSrcRootName :
        strSrcRootName + _T("\\") + strPathName;
    HANDLE directoryHandle = ::CreateFile(directory, FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    BY_HANDLE_FILE_INFORMATION identity = {};
    bool canRecurse = true;
    if (directoryHandle == INVALID_HANDLE_VALUE ||
        !::GetFileInformationByHandle(directoryHandle, &identity)) {
        if (directoryHandle != INVALID_HANDLE_VALUE) ::CloseHandle(directoryHandle);
        // Listing permission and metadata permission are independent. Never
        // drop an enumerable ordinary directory because identity is unavailable.
        // An unresolved junction is listed, but its descendants cannot safely
        // be followed without cycle detection; report that incomplete traversal.
        const DWORD attributes = ::GetFileAttributes(directory);
        canRecurse = attributes != INVALID_FILE_ATTRIBUTES &&
            !(attributes & FILE_ATTRIBUTE_REPARSE_POINT);
        if (!canRecurse) m_batchEnumerationErrors.push_back(directory);
    } else {
        ::CloseHandle(directoryHandle);
        const ULONGLONG directoryId = (static_cast<ULONGLONG>(identity.nFileIndexHigh) << 32) |
            identity.nFileIndexLow;
        if (!m_batchVisitedDirectories.insert(std::make_pair(identity.dwVolumeSerialNumber,
            directoryId)).second) return;
    }
    BOOL bWorking = finder.FindFile(strWildcard);
    if (!bWorking && ::GetLastError() != ERROR_FILE_NOT_FOUND &&
        ::GetLastError() != ERROR_NO_MORE_FILES)
        m_batchEnumerationErrors.push_back(directory);

	while (bWorking)
	{
		bWorking = finder.FindNextFile();
        if (!bWorking && ::GetLastError() != ERROR_NO_MORE_FILES &&
            ::GetLastError() != ERROR_SUCCESS)
            m_batchEnumerationErrors.push_back(directory);

		// skip	. and .. files;	otherwise, we'd
		// recur infinitely!

		if (finder.IsDots())
			continue;

		strPath	= finder.GetFilePath();

		// Now need to remove "root" from "path" to recalculate
		// new relative subpath
		strDirName = finder.GetFileName();
		if (strPathName.IsEmpty()) {
			strSubPath = strDirName;
		} else {
			strSubPath.Format(_T("%s\\%s"),(LPCTSTR)strPathName,(LPCTSTR)strDirName);
		}

		// if it's a directory,	recursively	search it
		if (finder.IsDirectory())
		{
			if (bSubdirs && canRecurse) {
				// Directory identity handles junction cycles without dropping their contents.
				GenBatchFileListRecurse(strSrcRootName,strDstRootName,strSubPath,bSubdirs,bExtractAll);
			}
		} else {
			// Empty entries are common in damaged/recovered directory trees.
			// Do not hand them to the legacy decoder (it displays a modal error).
			if (finder.GetLength() == 0)
				continue;
			// GetFilePath() includes both the path	& filename
			// when	called on a	file entry,	so there is	no need
			// to specifically call	GetFileName()
			//		 CString strFname =	finder.GetFileName();

			// Now perform final filtering check on file
			// and add to batch file list
			GenBatchFileListSingle(strSrcRootName,strDstRootName,strSubPath,bExtractAll);
		}
	}

	finder.Close();
}


// Perform processing on file selected by the batch recursion
// process GenBatchFileListRecurse().
//
// INPUT:
// - strSrcRootName		Starting path for input files
// - strDstRootName		Starting path for output files
// - strPathName		Path (below szSrcRootName) and filename for current input file
// - bExtractAll		Flag to extract all JPEG from file
//
void CJPEGsnoopCore::GenBatchFileListSingle(CString strSrcRootName,CString strDstRootName,CString strPathName,bool bExtractAll)
{
	//bool		bDoSubmit = false;
	int		nInd;

	CString		strFnameSrc;
	CString		strFnameDst;
	CString		strFnameOnly;
	CString		strFnameExt;
	CString		strFnameLog;
	CString		strFnameEmbed;

	strFnameSrc.Format(_T("%s\\%s"),(LPCTSTR)strSrcRootName,(LPCTSTR)strPathName);
	strFnameDst.Format(_T("%s\\%s"),(LPCTSTR)strDstRootName,(LPCTSTR)strPathName);

	// Extract the filename (without extension) and extension from
	// the full pathname.
	//
	// FIXME: Rewrite to use Windows APIs to do this or else
	// use the boost library as they will be more robust than
	// the simple searches for '\' and '.' that are done here.
	//  
#if 1
	// -----------
	strFnameOnly = strFnameSrc.Mid(strFnameSrc.ReverseFind('\\')+1);
	nInd = strFnameOnly.ReverseFind('.');
	// Extensionless files are normal in forensic input. Never pass -1 to
	// CString::Mid or accidentally treat a dot in a parent directory as
	// the file's extension.
	strFnameExt = nInd >= 0 ? strFnameOnly.Mid(nInd) : CString();
	if (nInd >= 0) strFnameOnly = strFnameOnly.Left(nInd);
	strFnameExt.MakeLower();
	// -----------
#else
	unsigned	nLen = strFnameSrc.GetLength();
	LPTSTR lpstrSrcFullpath = new TCHAR[nLen+1];
	_tcscpy_s(lpstrSrcFullpath,nLen+1,strFnameSrc);

	LPTSTR	lpstrSrcFnameAndExt = NULL;
	lpstrSrcFnameAndExt = PathFindFileName(lpstrSrcFullpath);
	...
#endif

	// Only process files that have an extension that implies JPEG
	// Batch processing is generally limited to files that appear to
	// represent a JPEG image (ie. ".jpg" an ".jpeg").
	//
	// TODO: Enable user to present list of extensions or disable
	// the check altogether.

	// TODO: Add Batch processing support for .PSD?

	bool	bProcessFile = false;

	// TODO: Support m_pAppConfig->strBatchExtensions
	if ((strFnameExt == _T(".jpg")) || (strFnameExt == _T(".jpeg"))) {
		bProcessFile = true;
	}
	if (bExtractAll) {

		// In the "Extract all" mode during batch processing, we disable
		// the extension check altogether as "Extract all" mode generally
		// implies that the files may not be standalone JPEG image files.
		// They could also be corrupt files that contain JPEG images.
		//
		// TODO: Provide additional configuration options ahead of time.
		bProcessFile = true;
	}

	if (bProcessFile) {

		// Generate the output log file name
		//
		// IMPORTANT NOTE:
		//   It is *essential* that this Append function work properly
		//   as it is used to generate the log filename from the
		//   image filename. Since we may be automatically overwriting
		//   the logfile, it is imperative that we ensure that there is
		//   no chance that the log filename happens to be the original
		//   JPEG filename.
		//
		//   In the interests of paranoia, we perform some extra checks
		//   here to ensure that this doesn't happen.

		strFnameLog = strFnameDst;
		strFnameLog.Append(_T(".txt"));

		// Now double check the filenames to ensure they don't match the image

		// - Is the last 4 characters of the strFname ".txt"?
		if (strFnameLog.Right(4) != _T(".txt")) {
			// Report error message and skip logfile save
			// TODO: Handle non-GUI mode
			AfxMessageBox(_T("ERROR: Internal error #10100"));
			return;
		}
		// - Is the strFnameLog different from the input filename (strFname)?
		if (strFnameLog == strPathName) {
			// Report error message and skip logfile save
			// TODO: Handle non-GUI mode
			AfxMessageBox(_T("ERROR: Internal error #10101"));
			return;
		}

		// Add filename pair to the list
		// - Input filename to analyze
		// - Output filename for associated log/report
		m_asBatchFiles.Add(strFnameSrc);
		m_asBatchDest.Add(strFnameDst);
		m_asBatchOutputs.Add(strFnameLog);
	}

}

// Return the number of files in the batch list
unsigned CJPEGsnoopCore::GetBatchFileCount()
{
	return m_asBatchFiles.GetCount();
}

// Return the filename at the batch index specified
CString CJPEGsnoopCore::GetBatchFileInfo(unsigned nFileInd)
{
	if (nFileInd < GetBatchFileCount()) {
		return m_asBatchFiles.GetAt(nFileInd);
	} else {
		return _T("???");
	}
}

// Perform AnalyzeFile() but handle any search modes first
//
// RETURN:
// - TRUE if file opened OK, FALSE if issue during open
//
BOOL CJPEGsnoopCore::DoAnalyzeOffset(CString strFname)
{
	// Handle the different file offset / search modes
	BOOL			bStatus = false;
	bool			bSearchResult = false;
	unsigned long	nStartPos = 0;
	unsigned long	nSearchPos = 0;
	if (m_pAppConfig->eCmdLineOffset == DEC_OFFSET_START) {
		// Decode at start of file
		m_pAppConfig->nPosStart = 0;
		bStatus = AnalyzeFile(strFname);
	} else if (m_pAppConfig->eCmdLineOffset == DEC_OFFSET_SRCH1) {
		// Decode at 1st SOI found in file
		m_pAppConfig->nPosStart = 0;
		bStatus = AnalyzeFile(strFname);
		if (bStatus) {
			if (!m_pJfifDec->GetDecodeStatus()) {
				// SOI not found at start, so begin search
				bStatus = AnalyzeOpen();
				nStartPos = m_pAppConfig->nPosStart;
				bSearchResult = B_BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos);
				AnalyzeClose();
				if (bSearchResult) {
					// If found, update offset & re-analyze
					m_pAppConfig->nPosStart = nSearchPos;
					bStatus = AnalyzeFile(strFname);
				}
			}
		}
	} else if (m_pAppConfig->eCmdLineOffset == DEC_OFFSET_SRCH2) {
		// Decode at 1st SOI found after start of file
		// Force a search
		m_pAppConfig->nPosStart = 0;
		bStatus = AnalyzeFile(strFname);
		if (bStatus) {
			bStatus = AnalyzeOpen();
			nStartPos = m_pAppConfig->nPosStart;
			bSearchResult = B_BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos);
			AnalyzeClose();
			if (bSearchResult) {
				// If found, update offset & re-analyze
				m_pAppConfig->nPosStart = nSearchPos;
				bStatus = AnalyzeFile(strFname);
			}
		}
	} else if (m_pAppConfig->eCmdLineOffset == DEC_OFFSET_POS) {
		// Decode from byte ### in file
		m_pAppConfig->nPosStart = m_pAppConfig->nCmdLineOffsetPos;
		bStatus = AnalyzeFile(strFname);
	} else {
		ASSERT(FALSE);
	}

	// bStatus reports the success in opening the file

	return bStatus;
}

// Process a file in the batch file list
//
// INPUT:
// - nFileInd			= Index into batch file list
// - bWriteLog			= Write out log file after processing file?
// - bExtractAll		= Perform extract-all on this file?
//
void CJPEGsnoopCore::DoBatchFileProcess(unsigned nFileInd,bool bWriteLog,bool bExtractAll,
	CString strExtractRoot,CString strRecoverFormats,unsigned uniqueRecoveryId,
	std::vector<CString>* exportedPaths,std::uint64_t maxJpegBytes,
	std::uint64_t minJpegBytes)
{
	m_legacyStages = modernjpeg::LegacyStageTimings();
	m_legacyOversizeSkipped = 0;
	m_legacyIoFailures = 0;
	m_pWBuf->ResetSignatureSearchStats();
	BOOL		bStatus = false;
	unsigned	nBatchFileCount;
	CString		strFnameFile;
	CString		strFnameDst;
	CString		strFnameLog;
	CString		strFnameEmbed;
	nBatchFileCount = GetBatchFileCount();
	if (nFileInd>=nBatchFileCount) {
		ASSERT(false);
		return;
	}

	//TODO: strFnameDst is not really used as it is base destination filename
	strFnameFile = m_asBatchFiles.GetAt(nFileInd);
	strFnameDst = m_asBatchDest.GetAt(nFileInd);
	strFnameLog = m_asBatchOutputs.GetAt(nFileInd);

	// Indicate that the file source has changed so that any image decoding is enabled
	J_ImgSrcChanged();

	// Save the current filename into the temporary config space
	// This is only done to assist debugging reporting
	m_pAppConfig->strCurFname = strFnameFile;

	// Handle the different file offset / search modes
	{
		modernjpeg::ScopedMilliseconds timer(m_legacyStages.initialMs);
		bStatus = DoAnalyzeOffset(strFnameFile);
	}

	if (!bStatus) {
		++m_legacyIoFailures;
		// If we had an issue opening the file, abort here
		// TODO: Consider whether we should alert the user (perhaps in direct window log write)
		return;
	}

	if (bWriteLog || bExtractAll) {
		// Now we need to ensure that the destination directory has been created
		// Build up the subdirectories as required
		BuildDirPath(strFnameDst);
	}

	// Save the output log
	if (bWriteLog) {
		modernjpeg::ScopedMilliseconds timer(m_legacyStages.logMs);
		DoLogSave(strFnameLog);
	}

	CString formats = _T(",") + strRecoverFormats + _T(",");
	formats.MakeUpper();
	const bool extractJpeg = strRecoverFormats == _T("*") ||
		formats.Find(_T(",JPG,")) >= 0 || formats.Find(_T(",JPEG,")) >= 0;
	if (bExtractAll && extractJpeg) {
		//
		// TODO: In the "Extract all" mode we should ask the
		// user for the full configuration ahead of the batch
		// process.

		// Create the filepath for any batch embedded JPEG extraction
		// Never mix recovered images with diagnostics. A numeric prefix
		// prevents overwrites when source files share the same basename.
		if (strExtractRoot.IsEmpty()) {
			// Preserve original behavior for legacy command-line invocations.
			strFnameEmbed = strFnameDst + _T(".export.jpg");
		} else {
			CString baseName = PathFindFileName(strFnameFile);
            if (m_inputViewBytes) {
                strFnameEmbed.Format(_T("%s\\JPG\\%08u_%s.at%016I64X.legacy.export.jpg"),
                    (LPCTSTR)strExtractRoot,
                    uniqueRecoveryId == 0xFFFFFFFFu ? nFileInd : uniqueRecoveryId,
                    (LPCTSTR)baseName, static_cast<unsigned __int64>(m_inputViewStart));
            } else {
			strFnameEmbed.Format(_T("%s\\JPG\\%08u_%s.legacy.export.jpg"),
				(LPCTSTR)strExtractRoot,
				uniqueRecoveryId == 0xFFFFFFFFu ? nFileInd : uniqueRecoveryId,
				(LPCTSTR)baseName);
            }
			BuildDirPath(strFnameEmbed);
		}

		CString		strInputFname		= strFnameFile;
		CString		strExportFname		= strFnameEmbed;
		bool		bOverlayEn			= false;
		bool		bForceSoi			= false;
		bool		bForceEoi			= false;
		bool		bIgnoreEoi			= false;
		bool		bExtractAllEn		= true;
		bool		bDhtAviInsert		= false;
		CString		strOutPath			= _T("");	// unused
			
		DoExtractEmbeddedJPEG(strInputFname,strExportFname,bOverlayEn,bForceSoi,bForceEoi,bIgnoreEoi,bExtractAllEn,bDhtAviInsert,strOutPath,exportedPaths,maxJpegBytes,minJpegBytes);
	}


	// Now submit entry to database!
#if 0	// Not supported currently
#ifdef BATCH_DO_DBSUBMIT
	bDoSubmit = m_pJfifDec->CompareSignature(true);
	if (bDoSubmit) {
		// FIXME: Check function param values. Might be outdated
		m_pJfifDec->PrepareSendSubmit(m_pJfifDec->m_strImgQualExif,m_pJfifDec->m_eDbReqSuggest,_T(""),_T("BATCH"));
	}
#endif
#endif
}


// --------------------------------------------------------------------
// --- END OF BATCH PROCESSING
// --------------------------------------------------------------------

// Ensure that the file system path exists,
// create the nested subdirectories as required
void CJPEGsnoopCore::BuildDirPath(CString strPath)
{
	// Now we need to ensure that the destination directory has been created
	// Build up the subdirectories as required
	//
	// Use PathRemoveFileSpec() to find the directory path instead of
	// simply looking for the last '\'. This should be safer.
	unsigned	nLen = strPath.GetLength();
	LPTSTR lpstrDstPathOnly = new TCHAR[nLen+1];
	_tcscpy_s(lpstrDstPathOnly,nLen+1,strPath);
	PathRemoveFileSpec(lpstrDstPathOnly);

	SHCreateDirectoryEx(NULL,lpstrDstPathOnly,NULL);
	
	if (lpstrDstPathOnly) {
		delete [] lpstrDstPathOnly;
		lpstrDstPathOnly = NULL;
	}
}


#if 0 //xxx
// Placeholder code for command-line call to extract JPEGs
void CJPEGsnoopCore::DoExtractEmbeddedJPEGCmdLine()
{
	// Determine if file is AVI
	// If so, default to DHT AVI insert mode
	// NOTE: Calling GetAviMode() requires that the CDocument JFIF decoder
	//       instance has processed the file.
	bool	bIsAvi,bIsMjpeg;
	m_pJfifDec->GetAviMode(bIsAvi,bIsMjpeg);
	dlgExport.m_bDhtAviInsert = bIsMjpeg;

	bExtractAllEn = true;
	bForceSoi = false;
	bForceEoi = false;
	bIgnoreEoi = false;
	bOverlayEn = false;
	bDhtAviInsert = bInsDhtAvi;

	DoExtractEmbeddedJPEG1(..);
}
#endif


// Extracts an embedded JPEG from the current file
// Also support extraction of all embedded JPEG from the file
//
// NOTE: In "Extract All" mode, all file types are processed.
//
// TODO:
// - strOutPath unused
void CJPEGsnoopCore::DoExtractEmbeddedJPEG(CString strInputFname,CString strOutputFname,
											bool bOverlayEn,bool bForceSoi,bool bForceEoi,bool bIgnoreEoi,bool bExtractAllEn,bool bDhtAviInsert,
											CString strOutPath,std::vector<CString>* exportedPaths,
											std::uint64_t maxJpegBytes,
											std::uint64_t minJpegBytes)
{
	unsigned int	nFileSize = 0;
	BOOL			bRet;

	if (!bExtractAllEn) {

		// ========================================================
		// Extract Single mode
		// ========================================================

		// For export, we need to analyze first to get some info
		// including suitability for export
		// AnalyzeOpen() calls require m_strPathName to be set
		m_strPathName = strInputFname;
		bRet = AnalyzeOpen();

		if (bRet) {
			AnalyzeFileDo();
		}

		// FIXME: Is this being used anywhere?
		// strTmp.Format(_T("0x%08X"),m_pJfifDec->GetPosEmbedStart());
       
		// If we are not in "extract all" mode, then check now to see if
		// the current file position looks OK to extract a valid JPEG.

		// Is the currently-decoded file in a suitable
		// state for JPEG extraction (ie. have we seen all
		// the necessary markers?)
		bRet = m_pJfifDec->ExportJpegPrepare(strInputFname,bForceSoi,bForceEoi,bIgnoreEoi);
		if (!bRet) {
			return;
		}

		// --------------------------------------------------------
		// Perform extraction of single embedded JPEG
		// --------------------------------------------------------

		if (m_lFileSize > 0xFFFFFFFFUL) {
			CString strTmp = _T("Extract file too large. Skipping.");
			glb_pDocLog->AddLineErr(strTmp);
			if (m_pAppConfig->bInteractive)
				AfxMessageBox(strTmp);

		} else {
			// Extract the JPEG file
			nFileSize = static_cast<unsigned>(m_lFileSize);
			bRet = m_pJfifDec->ExportJpegDo(strInputFname,strOutputFname,nFileSize,
				bOverlayEn,bDhtAviInsert,bForceSoi,bForceEoi);
			if (bRet && exportedPaths)
				exportedPaths->push_back(strOutputFname);
		}

		AnalyzeClose();


	} else {

		// ========================================================
		// Extract All mode
		// ========================================================

		ASSERT(strOutputFname != _T(""));

		// In extract-all, start at file offset 0
		m_pAppConfig->nPosStart = 0;

		// For added safety, reset the JFIF decoder state
		// Note that this is already covered by the AnalyzeFileDo() call to JFIF Process() later
		m_pJfifDec->Reset();


		// --------------------------------------------------------
		// Perform batch extraction of all embedded JPEGs
		// --------------------------------------------------------

		// Ensure we have no file state left over
		// FIXME: Do I really need this here?
		AnalyzeClose();

		// Batch parses many embedded JPEG candidates from the SAME source.
		// Keep one read-only CFile handle for the whole candidate loop, while
		// still resetting the window to byte zero before each parse. This
		// preserves the prior initial cache state, overlay/EOF fallback and
		// independent full parser reset, without repeated CreateFile/Close.
		if (!AnalyzeOpen()) {
			++m_legacyIoFailures;
			AnalyzeClose();
			return;
		}

		bool			bDoneBatch = false;
		bool			bFirstCandidate = true;
		unsigned		nExportCnt = 1;

		unsigned		nStartPos = 0;
		bool			bSearchResult = false;
		unsigned long	nSearchPos = 0;
		bool			bSkipFrame = false;


		// Determine the root filename
		// Filename selected by user: strEmbedFileName
		CString		strRootFileName;
		int			nExtInd;
		

		// FIXME: Do I really want to use strOutputFname? That is typically the log file
		nExtInd = strOutputFname.ReverseFind('.');
		ASSERT(nExtInd != -1);
		if (nExtInd == -1) {
			CString strTmp;
			strTmp.Format(_T("ERROR: Invalid filename [%s]"),(LPCTSTR)strOutputFname);
			glb_pDocLog->AddLineErr(strTmp);
			if (m_pAppConfig->bInteractive)
				AfxMessageBox(strTmp);
			return;
		}
		strRootFileName = strOutputFname.Left(nExtInd);
		CString		strOutputFnameTemp = _T("");

		// Loop through file until done
		while (!bDoneBatch) {

			bSkipFrame = false;

			// Create filename
			// 6 digits of numbering will support videos at 60 fps for over 4.5hrs.
			strOutputFnameTemp.Format(_T("%s.%06u.jpg"),(LPCTSTR)strRootFileName,nExportCnt);

			// Reset the exact initial cache window formerly created by
			// AnalyzeOpen() for each candidate; the file stays open.
			{
				modernjpeg::ScopedMilliseconds timer(m_legacyStages.parseMs);
				++m_legacyStages.parseCalls;
				if (bFirstCandidate)
					bFirstCandidate = false;
				else
					m_pWBuf->BufLoadWindow(0);

				// AnalyzeFileDo() also resets all JFIF decoder state for us
				// Perform the JFIF parsing & decoding
				// Decoding starts at file offset m_pAppConfig->nPosStart
				AnalyzeFileDo();

				// Is the currently-decoded file in a suitable state for JPEG extraction?
				// (ie. have we seen all the necessary markers?)
				bRet = m_pJfifDec->ExportJpegPrepare(strInputFname,bForceSoi,bForceEoi,bIgnoreEoi);
			}
			if (!bRet) {
				// Skip this particular frame
				bSkipFrame = true;
			}

			if (!bSkipFrame) {

				const std::uint64_t jpegStart = m_pJfifDec->GetPosEmbedStart();
				const std::uint64_t jpegEnd = m_pJfifDec->GetPosEmbedEnd();
				const bool exceedsExportLimit = maxJpegBytes &&
					jpegEnd >= jpegStart && jpegEnd - jpegStart > maxJpegBytes;
				const bool belowExportMinimum = minJpegBytes &&
					jpegEnd >= jpegStart && jpegEnd - jpegStart < minJpegBytes;
				if (exceedsExportLimit || belowExportMinimum) {
					++m_legacyOversizeSkipped;
					// Keep searching subsequent JPEG signatures. No partial JPEG is written.
				} else if (m_lFileSize > 0xFFFFFFFFULL) {
					CString strTmp;
					strTmp.Format(_T("ERROR: Extract file too large. Skipping. [Size=0x%I64X]"), m_lFileSize);
					glb_pDocLog->AddLineErr(strTmp);
					if (m_pAppConfig->bInteractive)
						AfxMessageBox(strTmp);
				} else {
					// Extract the JPEG file
					nFileSize = static_cast<unsigned>(m_lFileSize);
					{
						modernjpeg::ScopedMilliseconds timer(m_legacyStages.exportMs);
						bRet = m_pJfifDec->ExportJpegDo(strInputFname,strOutputFnameTemp,nFileSize,
							bOverlayEn,bDhtAviInsert,bForceSoi,bForceEoi);
					}
					if (!bRet) ++m_legacyIoFailures;
					if (bRet && exportedPaths)
						exportedPaths->push_back(strOutputFnameTemp);
				}

				// Still increment frame # even if we skipped export (due to file size)
				nExportCnt++;
			}


            // The large-file adapter enumerates EVERY global SOI itself.
            // Parse this view's first candidate once; nested SOIs have their own views.
            if (m_inputViewBytes) { bDoneBatch = true; continue; }

			// See if we can find the next embedded JPEG (file must still be open for this)
			ASSERT(m_bFileOpened);
			nStartPos = m_pAppConfig->nPosStart;
			m_pJfifDec->ImgSrcChanged();

			{
				modernjpeg::ScopedMilliseconds timer(m_legacyStages.searchMs);
				++m_legacyStages.searchCalls;
				bSearchResult = m_pWBuf->BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos);
			}
			if (bSearchResult) {

				// Set starting file offset
				m_pAppConfig->nPosStart = nSearchPos;

				// The NEXT loop iteration reopens this same input and calls
				// AnalyzeFileDo() before ExportJpegPrepare()/ExportJpegDo().
				// Parsing it here was redundant: the next AnalyzeFileDo() clears
				// the temporary log and reparses this very same marker sequence.
				// The entropy/pixel decode remains enabled on the next pass via
				// ImgSrcChanged(); it still happens once per candidate.

			} else {
				// No SOI Marker found in Forward search -> Stop batch
				bDoneBatch = true;
			}

			// Keep the input stream alive until all candidate markers are done.

		} // bDoneBatch

		// Close the file in case we aborted above
		AnalyzeClose();

	} // bExtractAllEn


}

// ==============================================

// ----------------------------------------------
// Accessors for CjfifDecode
// ----------------------------------------------

void CJPEGsnoopCore::J_GetAviMode(bool &bIsAvi,bool &bIsMjpeg)
{
	m_pJfifDec->GetAviMode(bIsAvi,bIsMjpeg);
}

void CJPEGsnoopCore::J_SetAviMode(bool bIsAvi,bool bIsMjpeg)
{
	m_pJfifDec->SetAviMode(bIsAvi,bIsMjpeg);
}

void CJPEGsnoopCore::J_ImgSrcChanged()
{
	m_pJfifDec->ImgSrcChanged();
}

unsigned long CJPEGsnoopCore::J_GetPosEmbedStart()
{
	return m_pJfifDec->GetPosEmbedStart();
}

unsigned long CJPEGsnoopCore::J_GetPosEmbedEnd()
{
	return m_pJfifDec->GetPosEmbedEnd();
}

void CJPEGsnoopCore::J_GetDecodeSummary(CString &strHash,CString &strHashRot,CString &strImgExifMake,CString &strImgExifModel,
										CString &strImgQualExif,CString &strSoftware,teDbAdd &eDbReqSuggest)
{
	m_pJfifDec->GetDecodeSummary(strHash,strHashRot,strImgExifMake,strImgExifModel,strImgQualExif,strSoftware,eDbReqSuggest);
}

unsigned CJPEGsnoopCore::J_GetDqtZigZagIndex(unsigned nInd,bool bZigZag)
{
	return m_pJfifDec->GetDqtZigZagIndex(nInd,bZigZag);
}

unsigned CJPEGsnoopCore::J_GetDqtQuantStd(unsigned nInd)
{
	return m_pJfifDec->GetDqtQuantStd(nInd);
}

void CJPEGsnoopCore::J_SetStatusBar(CStatusBar* pStatBar)
{
	m_pJfifDec->SetStatusBar(pStatBar);
}

void CJPEGsnoopCore::J_ProcessFile(CFile* inFile)
{
	m_pJfifDec->ProcessFile(inFile);
}

void CJPEGsnoopCore::J_PrepareSendSubmit(CString strQual,teSource eUserSource,CString strUserSoftware,CString strUserNotes)
{
	m_pJfifDec->PrepareSendSubmit(strQual,eUserSource,strUserSoftware,strUserNotes);
}


// ----------------------------------------------
// Accessors for CwindowBuf
// ----------------------------------------------

void CJPEGsnoopCore::B_SetStatusBar(CStatusBar* pStatBar)
{
	m_pWBuf->SetStatusBar(pStatBar);
}

void CJPEGsnoopCore::B_BufLoadWindow(unsigned long nPosition)
{
	m_pWBuf->BufLoadWindow(nPosition);
}

void CJPEGsnoopCore::B_BufFileSet(CFile* inFile)
{
	m_pWBuf->BufFileSet(inFile);
}

void CJPEGsnoopCore::B_BufFileUnset()
{
	m_pWBuf->BufFileUnset();
}

BYTE CJPEGsnoopCore::B_Buf(unsigned long nOffset,bool bClean)
{
	return m_pWBuf->Buf(nOffset,bClean);
}

bool CJPEGsnoopCore::B_BufSearch(unsigned long nStartPos, unsigned nSearchVal, unsigned nSearchLen,
						   bool bDirFwd, unsigned long &nFoundPos)
{
	return m_pWBuf->BufSearch(nStartPos,nSearchVal,nSearchLen,bDirFwd,nFoundPos);
}

bool CJPEGsnoopCore::B_OverlayInstall(unsigned nOvrInd, BYTE* pOverlay,unsigned nLen,unsigned nBegin,
							unsigned nMcuX,unsigned nMcuY,unsigned nMcuLen,unsigned nMcuLenIns,
							int nAdjY,int nAdjCb,int nAdjCr)
{
	return m_pWBuf->OverlayInstall(nOvrInd,pOverlay,nLen,nBegin,nMcuX,nMcuY,nMcuLen,nMcuLenIns,nAdjY,nAdjCb,nAdjCr);
}

void CJPEGsnoopCore::B_OverlayRemoveAll()
{
	m_pWBuf->OverlayRemoveAll();
}

bool CJPEGsnoopCore::B_OverlayGet(unsigned nOvrInd, BYTE* &pOverlay,unsigned &nLen,unsigned &nBegin)
{
	return m_pWBuf->OverlayGet(nOvrInd,pOverlay,nLen,nBegin);
}

// ----------------------------------------------
// Accessors for CImgDec
// ----------------------------------------------
void CJPEGsnoopCore::I_SetStatusBar(CStatusBar* pStatBar)
{
	m_pImgDec->SetStatusBar(pStatBar);
}

unsigned CJPEGsnoopCore::I_GetDqtEntry(unsigned nTblDestId, unsigned nCoeffInd)
{
	return m_pImgDec->GetDqtEntry(nTblDestId,nCoeffInd);
}

void CJPEGsnoopCore::I_SetPreviewMode(unsigned nMode)
{
	m_pImgDec->SetPreviewMode(nMode);
}

unsigned CJPEGsnoopCore::I_GetPreviewMode()
{
	return m_pImgDec->GetPreviewMode();
}

void CJPEGsnoopCore::I_SetPreviewYccOffset(unsigned nMcuX,unsigned nMcuY,int nY,int nCb,int nCr)
{
	m_pImgDec->SetPreviewYccOffset(nMcuX,nMcuY,nY,nCb,nCr);
}

void CJPEGsnoopCore::I_GetPreviewYccOffset(unsigned &nMcuX,unsigned &nMcuY,int &nY,int &nCb,int &nCr)
{
	m_pImgDec->GetPreviewYccOffset(nMcuX,nMcuY,nY,nCb,nCr);
}

void CJPEGsnoopCore::I_SetPreviewMcuInsert(unsigned nMcuX,unsigned nMcuY,int nLen)
{
	m_pImgDec->SetPreviewMcuInsert(nMcuX,nMcuY,nLen);
}

void CJPEGsnoopCore::I_GetPreviewMcuInsert(unsigned &nMcuX,unsigned &nMcuY,unsigned &nLen)
{
	m_pImgDec -> GetPreviewMcuInsert(nMcuX,nMcuY,nLen);
}

void CJPEGsnoopCore::I_SetPreviewZoom(bool bInc,bool bDec,bool bSet,unsigned nVal)
{
	m_pImgDec->SetPreviewZoom(bInc,bDec,bSet,nVal);
}

unsigned CJPEGsnoopCore::I_GetPreviewZoomMode()
{
	return m_pImgDec->GetPreviewZoomMode();
}

float CJPEGsnoopCore::I_GetPreviewZoom()
{
	return m_pImgDec->GetPreviewZoom();
}

bool CJPEGsnoopCore::I_GetPreviewOverlayMcuGrid()
{
	return m_pImgDec->GetPreviewOverlayMcuGrid();
}

void CJPEGsnoopCore::I_SetPreviewOverlayMcuGridToggle()
{
	m_pImgDec->SetPreviewOverlayMcuGridToggle();
}

CPoint CJPEGsnoopCore::I_PixelToMcu(CPoint ptPix)
{
	return m_pImgDec->PixelToMcu(ptPix);
}

CPoint CJPEGsnoopCore::I_PixelToBlk(CPoint ptPix)
{
	return m_pImgDec->PixelToBlk(ptPix);
}

unsigned CJPEGsnoopCore::I_McuXyToLinear(CPoint ptMcu)
{
	return m_pImgDec->McuXyToLinear(ptMcu);
}

void CJPEGsnoopCore::I_GetImageSize(unsigned &nX,unsigned &nY)
{
	m_pImgDec->GetImageSize(nX,nY);
}

void CJPEGsnoopCore::I_GetPixMapPtrs(short* &pMapY,short* &pMapCb,short* &pMapCr)
{
	m_pImgDec->GetPixMapPtrs(pMapY,pMapCb,pMapCr);
}

void CJPEGsnoopCore::I_GetDetailVlc(bool &bDetail,unsigned &nX,unsigned &nY,unsigned &nLen)
{
	m_pImgDec->GetDetailVlc(bDetail,nX,nY,nLen);
}

void CJPEGsnoopCore::I_SetDetailVlc(bool bDetail,unsigned nX,unsigned nY,unsigned nLen)
{
	m_pImgDec->SetDetailVlc(bDetail,nX,nY,nLen);
}

unsigned CJPEGsnoopCore::I_GetMarkerCount()
{
	return m_pImgDec->GetMarkerCount();
}

void CJPEGsnoopCore::I_SetMarkerBlk(unsigned nBlkX,unsigned nBlkY)
{
	m_pImgDec->SetMarkerBlk(nBlkX,nBlkY);
}

CPoint CJPEGsnoopCore::I_GetMarkerBlk(unsigned nInd)
{
	return m_pImgDec->GetMarkerBlk(nInd);
}

void CJPEGsnoopCore::I_SetStatusText(CString strText)
{
	m_pImgDec->SetStatusText(strText);
}

CString CJPEGsnoopCore::I_GetStatusYccText()
{
	return m_pImgDec->GetStatusYccText();
}

void CJPEGsnoopCore::I_SetStatusYccText(CString strText)
{
	m_pImgDec->SetStatusYccText(strText);
}

CString CJPEGsnoopCore::I_GetStatusMcuText()
{
	return m_pImgDec->GetStatusMcuText();
}

void CJPEGsnoopCore::I_SetStatusMcuText(CString strText)
{
	m_pImgDec->SetStatusMcuText(strText);
}

CString CJPEGsnoopCore::I_GetStatusFilePosText()
{
	return m_pImgDec->GetStatusFilePosText();
}

void CJPEGsnoopCore::I_SetStatusFilePosText(CString strText)
{
	m_pImgDec->SetStatusFilePosText(strText);
}

void CJPEGsnoopCore::I_GetBitmapPtr(unsigned char* &pBitmap)
{
	m_pImgDec->GetBitmapPtr(pBitmap);
}

void CJPEGsnoopCore::I_LookupFilePosMcu(unsigned nMcuX,unsigned nMcuY, unsigned &nByte, unsigned &nBit)
{
	m_pImgDec->LookupFilePosMcu(nMcuX,nMcuY,nByte,nBit);
}

void CJPEGsnoopCore::I_LookupFilePosPix(unsigned nPixX,unsigned nPixY, unsigned &nByte, unsigned &nBit)
{
	m_pImgDec->LookupFilePosPix(nPixX,nPixY,nByte,nBit);
}

void CJPEGsnoopCore::I_LookupBlkYCC(unsigned nBlkX,unsigned nBlkY,int &nY,int &nCb,int &nCr)
{
	m_pImgDec->LookupBlkYCC(nBlkX,nBlkY,nY,nCb,nCr);
}

void CJPEGsnoopCore::I_ViewOnDraw(CDC* pDC,CRect rectClient,CPoint ptScrolledPos,CFont* pFont, CSize &szNewScrollSize)
{
	m_pImgDec->ViewOnDraw(pDC,rectClient,ptScrolledPos,pFont,szNewScrollSize);
}

void CJPEGsnoopCore::I_GetPreviewPos(unsigned &nX,unsigned &nY)
{
	m_pImgDec->GetPreviewPos(nX,nY);
}

void CJPEGsnoopCore::I_GetPreviewSize(unsigned &nX,unsigned &nY)
{
	m_pImgDec->GetPreviewSize(nX,nY);
}

bool CJPEGsnoopCore::I_IsPreviewReady()
{
	return m_pImgDec->IsPreviewReady();
}
