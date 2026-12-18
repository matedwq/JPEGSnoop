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
// - This module parses the Photoshop PSD and 8BIM segments (APP13)
// - No rendering is done
//
// ==========================================================================

#pragma once

#include "../native_core/ByteWindow.h"
#include "Definitions.h"
#include "Context.h"

#include "Raster32.h"

namespace jpegsnoop::forensic {

//
// Structure used for each IPTC field
// - NUM     : binary number
// - STR     : alphabetic characters, graphic characters, numeric character
// - HEX     :
enum teIptcType { IPTC_T_NUM, IPTC_T_NUM1, IPTC_T_NUM2, IPTC_T_HEX, IPTC_T_STR, IPTC_T_UNK, IPTC_T_END };
struct tsIptcField {
	unsigned	nRecord;
	unsigned	nDataSet;
	teIptcType	eFldType;
	std::wstring		strFldName;
};

// Structure used for each Image Resource Block (8BIM) record
enum teBimType { BIM_T_UNK, BIM_T_STR, BIM_T_HEX,
	BIM_T_IPTC_NAA,
	BIM_T_JPEG_QUAL,
	BIM_T_PS_SLICES,
	BIM_T_PS_THUMB_RES,
	BIM_T_PS_DESCRIPTOR,
	BIM_T_PS_VER_INFO,
	BIM_T_PS_RESOLUTION_INFO,
	BIM_T_PS_PRINT_SCALE,
	BIM_T_PS_PIXEL_ASPECT_RATIO,
	BIM_T_PS_DOC_SPECIFIC_SEED,
	BIM_T_PS_GRID_GUIDES,
	BIM_T_PS_GLOBAL_ANGLE,
	BIM_T_PS_GLOBAL_ALTITUDE,
	BIM_T_PS_PRINT_FLAGS,
	BIM_T_PS_PRINT_FLAGS_INFO,
	BIM_T_PS_COPYRIGHT_FLAG,
	BIM_T_PS_LAYER_STATE_INFO,
	BIM_T_PS_LAYER_GROUP_INFO,
	BIM_T_PS_LAYER_GROUP_ENABLED,
	BIM_T_PS_LAYER_SELECT_ID,
	BIM_T_PS_STR_UNI,
	BIM_T_PS_STR_ASC,
	BIM_T_PS_STR_ASC_LONG,
	BIM_T_END
};
struct tsBimRecord {
	unsigned	nCode;			// Code value or start code for range
	unsigned	nCodeEnd;		// 0x0000 if not a range, else specifies last code value
	teBimType	eBimType;
	std::wstring		strRecordName;
};


// Structure used for each enumerated field in IRB decoding
enum teBimEnumField {
	BIM_T_ENUM_UNK,
	BIM_T_ENUM_FILE_HDR_COL_MODE,
	BIM_T_ENUM_RESOLUTION_INFO_RES_UNIT,
	BIM_T_ENUM_RESOLUTION_INFO_WIDTH_UNIT,
	BIM_T_ENUM_PRINT_SCALE_STYLE,
	BIM_T_ENUM_GRID_GUIDE_DIR,
	BIM_T_ENUM_BLEND_MODE_KEY,
	BIM_T_ENUM_END
};
struct tsBimEnum {
	teBimEnumField	eBimEnum;
	unsigned		nVal;
	std::wstring			strVal;
};

// Byte Swap enable for Photoshop decoding
#define PS_BSWAP	false

// Define the 8BIM/IRB hex output display characteristics
#define PS_HEX_MAX_INLINE	16		// Threshold for displaying hex in-line with field name
#define PS_HEX_MAX_ROW		16		// Maximum number of bytes to report per line
#define PS_HEX_TOTAL		128		// Total number of bytes to report before clipping

// Define the maximum length Unicode string to display
#define PS_MAX_UNICODE_STRLEN 256

// Information about layer and channels within it
struct tsLayerInfo {
	unsigned	nNumChans;
	unsigned*	pnChanLen;
	unsigned*	pnChanID;
	unsigned	nWidth;
	unsigned	nHeight;
};

// From Layer Info
struct tsLayerAllInfo {
	unsigned		nNumLayers;
	tsLayerInfo*	psLayers;
};

// From File Header
struct tsImageInfo {
	unsigned		nImageWidth;
	unsigned		nImageHeight;
	unsigned		nNumChans;
	unsigned		nDepthBpp;
};

class PsdDecoder
{
public:
	PsdDecoder(DecodeContext& context, core::NativeWindow* pWBuf,core::AnalysisLog* pLog);
	~PsdDecoder(void);

	void			Reset();

	bool			DecodePsd(std::uint32_t nPos,Raster32* pDibTemp,unsigned &nWidth,unsigned &nHeight);
	bool			PhotoshopParseImageResourceBlock(std::uint32_t &nPos,unsigned nIndent);

private:
	std::wstring			PhotoshopParseGetLStrAsc(std::uint32_t &nPos);
	std::wstring			PhotoshopParseIndent(unsigned nIndent);
	void			PhotoshopParseReportNote(unsigned nIndent,std::wstring strNote);
	std::wstring			PhotoshopParseLookupEnum(teBimEnumField eEnumField,unsigned nVal);
	void			PhotoshopParseReportFldNum(unsigned nIndent,std::wstring strField,unsigned nVal,std::wstring strUnits);
	void			PhotoshopParseReportFldBool(unsigned nIndent,std::wstring strField,unsigned nVal);
	void			PhotoshopParseReportFldEnum(unsigned nIndent,std::wstring strField,teBimEnumField eEnumField,unsigned nVal);
	void			PhotoshopParseReportFldFixPt(unsigned nIndent,std::wstring strField,unsigned nVal,std::wstring strUnits);
	void			PhotoshopParseReportFldFloatPt(unsigned nIndent,std::wstring strField,unsigned nVal,std::wstring strUnits);
	void			PhotoshopParseReportFldDoublePt(unsigned nIndent,std::wstring strField,unsigned nVal1,unsigned nVal2,std::wstring strUnits);
	void			PhotoshopParseReportFldStr(unsigned nIndent,std::wstring strField,std::wstring strVal);
	void			PhotoshopParseReportFldOffset(unsigned nIndent,std::wstring strField,std::uint32_t nOffset);
	void			PhotoshopParseReportFldHex(unsigned nIndent,std::wstring strField,std::uint32_t nPosStart,unsigned nLen);
	void			PhotoshopParseThumbnailResource(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseSliceHeader(std::uint32_t &nPos,unsigned nIndent,std::uint32_t nPosEnd);
	void			PhotoshopParseSliceResource(std::uint32_t &nPos,unsigned nIndent,std::uint32_t nPosEnd);
	void			PhotoshopParseDescriptor(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseList(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseInteger(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseBool(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseEnum(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseStringUni(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseHandleOsType(std::wstring strOsType,std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseFileHeader(std::uint32_t &nPos,unsigned nIndent,tsImageInfo* psImageInfo);
	void			PhotoshopParseColorModeSection(std::uint32_t &nPos,unsigned nIndent);
	bool			PhotoshopParseImageResourcesSection(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseVersionInfo(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseResolutionInfo(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParsePrintScale(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParsePixelAspectRatio(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseDocSpecificSeed(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseGridGuides(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseGlobalAngle(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseGlobalAltitude(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParsePrintFlags(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParsePrintFlagsInfo(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseCopyrightFlag(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseLayerStateInfo(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseLayerGroupInfo(std::uint32_t &nPos,unsigned nIndent,unsigned nLen);
	void			PhotoshopParseLayerGroupEnabled(std::uint32_t &nPos,unsigned nIndent,unsigned nLen);
	void			PhotoshopParseLayerSelectId(std::uint32_t &nPos,unsigned nIndent);
	void			PhotoshopParseJpegQuality(std::uint32_t &nPos,unsigned nIndent,std::uint32_t nPosEnd);

	bool			PhotoshopParseLayerMaskInfo(std::uint32_t &nPos,unsigned nIndent,Raster32* pDibTemp);
	bool			PhotoshopParseLayerInfo(std::uint32_t &nPos,unsigned nIndent,Raster32* pDibTemp);
	bool			PhotoshopParseLayerRecord(std::uint32_t &nPos,unsigned nIndent,tsLayerInfo* psLayerInfo);
	bool			PhotoshopParseLayerMask(std::uint32_t &nPos,unsigned nIndent);
	bool			PhotoshopParseLayerBlendingRanges(std::uint32_t &nPos,unsigned nIndent);
	bool			PhotoshopParseChannelImageData(std::uint32_t &nPos,unsigned nIndent,unsigned nWidth,unsigned nHeight,unsigned nChan,unsigned char* pDibBits);
	bool			PhotoshopParseGlobalLayerMaskInfo(std::uint32_t &nPos,unsigned nIndent);
	bool			PhotoshopParseAddtlLayerInfo(std::uint32_t &nPos,unsigned nIndent);
	bool			PhotoshopParseImageData(std::uint32_t &nPos,unsigned nIndent,tsImageInfo* psImageInfo,unsigned char* pDibBits);

	bool			PhotoshopDecodeRowUncomp(std::uint32_t &nPos,unsigned nWidth,unsigned nHeight,unsigned nRow,unsigned nChanID,unsigned char* pDibBits);
	bool			PhotoshopDecodeRowRle(std::uint32_t &nPos,unsigned nWidth,unsigned nHeight,unsigned nRow,unsigned nRowLen,unsigned nChanID,unsigned char* pDibBits);

	std::wstring			PhotoshopDispHexWord(unsigned nVal);

	// 8BIM
	std::wstring			PhotoshopParseGetBimLStrUni(std::uint32_t nPos,unsigned &nPosOffset);
	bool			FindBimRecord(unsigned nBimId,unsigned &nFldInd);

	// IPTC
	void			DecodeIptc(std::uint32_t &nPos,unsigned nLen,unsigned nIndent);
	bool			LookupIptcField(unsigned nRecord,unsigned nDataSet,unsigned &nFldInd);
	std::wstring			DecodeIptcValue(teIptcType eIptcType,unsigned nFldCnt,std::uint32_t nPos);

	std::uint8_t			Buf(std::uint32_t offset,bool bClean);

private:
	// Configuration
	DecodeContext& context_;

	// General classes required for decoding
	core::NativeWindow*		m_pWBuf;
	core::AnalysisLog*		m_pLog;

	bool			m_bAbort;		// Abort continued decode?

public:
	bool			m_bPsd;
	unsigned		m_nQualitySaveAs;
	unsigned		m_nQualitySaveForWeb;

	bool			m_bDisplayLayer;
	unsigned		m_nDisplayLayerInd;
	bool			m_bDisplayImage;
};


} // namespace jpegsnoop::forensic
