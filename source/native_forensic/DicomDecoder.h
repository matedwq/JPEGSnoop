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

// ==========================================================================
// CLASS DESCRIPTION:
// - This module parses DICOM files
// - No rendering is done
//
// ==========================================================================

#pragma once

#include <cstdint>
#include "../native_core/ByteWindow.h"
#include "Definitions.h"
#include "Context.h"

namespace jpegsnoop::forensic {


// Structure used for each Tag entry
// Reference: Types defined in Part 3, Section 5.2
enum teDicomType { DICOM_T_UNK,
	DICOM_T_TYPE1,
	DICOM_T_TYPE1C,
	DICOM_T_TYPE3,
	DICOM_T_END };
// Definition of Group & Element in Part 10, Section 5
struct tsDicomTag {
    unsigned short nTagGroup;
    unsigned short nTagElement;
    teDicomType eTagType;
    const wchar_t* strTagName;
};

// Definition of Transfer Syntaxes and other UIDs
struct tsDicomTagSpec {
    unsigned short nTagGroup;
    unsigned short nTagElement;
    const wchar_t* strVal;
    const wchar_t* strDefinition;
};

extern const tsDicomTag asDicomTags[];
extern const unsigned kDicomTagCount;
extern const unsigned short kDicomTagOrder[];
extern const std::uint32_t kDicomTagKeys[];
extern const tsDicomTagSpec asTagSpecial[];
extern const unsigned kDicomSpecialCount;

struct tsTagDetail {
	unsigned		nTagGroup;
	unsigned		nTagElement;
	std::wstring			strVR;
	unsigned		nLen;
	unsigned		nOffset;		// Offset after parsing this tag

	bool			bVrExplicit;
	bool			bLen4B;

	bool			bTagOk;
	std::wstring			strTag;
	bool			bValOk;
	std::wstring			strVal;

	bool			bTagIsJpeg;
	std::uint32_t	nPosJpeg;

	tsTagDetail() {
		Reset();
	};
	void Reset() {
		nTagGroup		= 0;
		nTagElement		= 0;
		strVR			= L"";
		nLen			= 0;
		nOffset			= 0;

		bVrExplicit		= false;
		bLen4B			= false;

		bTagOk			= false;
		strTag			= L"";
		bValOk			= false;
		strVal			= L"";

		bTagIsJpeg		= false;
		nPosJpeg		= 0;
	};
};


// Byte Swap enable for DICOM decoding
#define DC_BSWAP	true

// Define the DICOM hex output display characteristics
#define DC_HEX_MAX_INLINE	16		// Threshold for displaying hex in-line with field name
#define DC_HEX_MAX_ROW		16		// Maximum number of bytes to report per line
#define DC_HEX_TOTAL		128		// Total number of bytes to report before clipping

// Define the maximum length Unicode string to display
#define DC_MAX_UNICODE_STRLEN 256


class DicomDecoder
{
public:
	DicomDecoder(DecodeContext& context, core::NativeWindow* pWBuf,core::AnalysisLog* pLog);
	~DicomDecoder(void);

	void			Reset();

	bool			DecodeDicom(std::uint32_t nPos,std::uint32_t nPosFileEnd,std::uint32_t &nPosJpeg);
	//bool			DecodeTagHeader(unsigned long nPos,CString &strTag,CString &strVR,unsigned &nLen,unsigned &nOffset,unsigned long &nPosJpeg);
	bool			GetTagHeader(std::uint32_t nPos,tsTagDetail &sTagDetail);
	bool			FindTag(unsigned nTagGroup,unsigned nTagElement,unsigned &nFldInd);

	std::uint8_t			Buf(std::uint32_t offset,bool bClean);

	std::wstring			ParseIndent(unsigned nIndent);
	void			ReportFldStr(unsigned nIndent,std::wstring strField,std::wstring strVal);
	void			ReportFldStrEnc(unsigned nIndent,std::wstring strField,std::wstring strVal,std::wstring strEncVal);
	void			ReportFldHex(unsigned nIndent,std::wstring strField,std::uint32_t nPosStart,unsigned nLen);
	void			ReportFldEnum(unsigned nIndent,std::wstring strField,unsigned nTagGroup,unsigned nTagElement,std::wstring strVal);
	bool			LookupEnum(unsigned nTagGroup,unsigned nTagElement,std::wstring strVal,std::wstring &strDesc);

private:
	// Configuration
	DecodeContext& context_;

	// General classes required for decoding
	core::NativeWindow*		m_pWBuf;
	core::AnalysisLog*		m_pLog;

public:
	bool			m_bDicom;
	bool			m_bJpegEncap;
	bool			m_bJpegEncapOffsetNext;

};


} // namespace jpegsnoop::forensic
