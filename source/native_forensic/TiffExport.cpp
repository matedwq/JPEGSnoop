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

#include "Common.h"

#include "TiffExport.h"

namespace jpegsnoop::forensic {


TiffEncoder::TiffEncoder() : m_nPtrIfdExtra(0), m_nPtrImg(0), m_nPos(0),
    m_bPreCalc(false), m_nNumIfd(0), m_nIfdExtraLen(0) {}
TiffEncoder::~TiffEncoder() = default;

void TiffEncoder::Emit(const void* data, std::size_t bytes) {
    if (!writer_(std::span(static_cast<const std::uint8_t*>(data), bytes))) throw WriteFailure{};
}

bool TiffEncoder::Encode(Writer writer, bool ycc, bool sixteenBit,
                         std::span<const std::uint8_t> pixels, unsigned width, unsigned height) {
    const std::uint64_t bytes = std::uint64_t{width} * height * (sixteenBit ? 6 : 3);
    if (!writer || !width || !height || width > 65535 || height > 65535 ||
        bytes > 512ull * 1024 * 1024 || (!pixels.empty() && pixels.size() != bytes)) return false;
    writer_ = std::move(writer);
    m_pIfdExtraBuf.reset();
    try {
        EncodeBody(ycc, sixteenBit, pixels.empty() ? nullptr : pixels.data(), width, height);
    } catch (const WriteFailure&) {
        m_pIfdExtraBuf.reset();
        writer_ = {};
        return false;
    } catch (...) {
        m_pIfdExtraBuf.reset();
        writer_ = {};
        throw;
    }
    writer_ = {};
    return true;
}

void TiffEncoder::WriteVal8(std::uint8_t nVal)
{
	if (!m_bPreCalc) {
		Emit(&nVal,1);
	}
	m_nPos += 1;
}
void TiffEncoder::WriteIfdExtraBuf8(std::uint8_t nVal)
{
	if (!m_bPreCalc) {
		assert(m_pIfdExtraBuf);
		m_pIfdExtraBuf[m_nIfdExtraLen+0] = nVal;
	}
	m_nIfdExtraLen += 1;

}

void TiffEncoder::WriteVal16(unsigned short nVal)
{
	if (!m_bPreCalc) {
		std::uint8_t	nTmp[2];
		nTmp[0] = (nVal & 0xFF00) >> 8;
		nTmp[1] = (nVal & 0x00FF) >> 0;
		Emit(&(nTmp[0]),1);
		Emit(&(nTmp[1]),1);
	}
	m_nPos += 2;
}
void TiffEncoder::WriteIfdExtraBuf16(unsigned short nVal)
{
	if (!m_bPreCalc) {
		std::uint8_t	nTmp[2];
		nTmp[0] = (nVal & 0xFF00) >> 8;
		nTmp[1] = (nVal & 0x00FF) >> 0;
		assert(m_pIfdExtraBuf);
		m_pIfdExtraBuf[m_nIfdExtraLen+0] = nTmp[0];
		m_pIfdExtraBuf[m_nIfdExtraLen+1] = nTmp[1];
	}
	m_nIfdExtraLen += 2;
}


void TiffEncoder::WriteVal32(unsigned int nVal)
{
	if (!m_bPreCalc) {
		std::uint8_t	nTmp[4];
		nTmp[0] = static_cast<std::uint8_t>((nVal & 0xFF000000) >> 24);
		nTmp[1] = static_cast<std::uint8_t>((nVal & 0x00FF0000) >> 16);
		nTmp[2] = static_cast<std::uint8_t>((nVal & 0x0000FF00) >> 8);
		nTmp[3] = static_cast<std::uint8_t>((nVal & 0x000000FF) >> 0);
		Emit(&(nTmp[0]),1);
		Emit(&(nTmp[1]),1);
		Emit(&(nTmp[2]),1);
		Emit(&(nTmp[3]),1);
	}
	m_nPos += 4;
}
void TiffEncoder::WriteIfdExtraBuf32(unsigned int nVal)
{
	if (!m_bPreCalc) {
		std::uint8_t	nTmp[4];
		nTmp[0] = static_cast<std::uint8_t>((nVal & 0xFF000000) >> 24);
		nTmp[1] = static_cast<std::uint8_t>((nVal & 0x00FF0000) >> 16);
		nTmp[2] = static_cast<std::uint8_t>((nVal & 0x0000FF00) >> 8);
		nTmp[3] = static_cast<std::uint8_t>((nVal & 0x000000FF) >> 0);
		assert(m_pIfdExtraBuf);
		m_pIfdExtraBuf[m_nIfdExtraLen+0] = nTmp[0];
		m_pIfdExtraBuf[m_nIfdExtraLen+1] = nTmp[1];
		m_pIfdExtraBuf[m_nIfdExtraLen+2] = nTmp[2];
		m_pIfdExtraBuf[m_nIfdExtraLen+3] = nTmp[3];
	}
	m_nIfdExtraLen += 4;
}


void TiffEncoder::WriteIfdEntrySingle(unsigned short nTag,unsigned short nType,unsigned nValOffset)
{
	unsigned	nNum;

	nNum = 1;
	WriteVal16(nTag);
	WriteVal16(nType);
	WriteVal32(nNum);
	switch (nType) {
		case TIFF_TYPE_BYTE:
			WriteVal8(static_cast<std::uint8_t>(nValOffset));
			WriteVal8(0x00);
			WriteVal16(0x0000);
			break;
		case TIFF_TYPE_ASCII:
			// The value of the Count part of an ASCII field entry includes the NUL
			// Therefore, it is not valid for a "Single" entry.
			assert(false);
			break;
		case TIFF_TYPE_SHORT:
			WriteVal16(static_cast<unsigned short>(nValOffset));
			WriteVal16(0x0000);
			break;
		case TIFF_TYPE_LONG:
			WriteVal32(nValOffset);
			break;
		default:
			assert(false);
			break;
	}
	m_nNumIfd++;
}

/*
Types
The field types and their sizes are:
1 = BYTE 8-bit unsigned integer.
2 = ASCII 8-bit byte that contains a 7-bit ASCII code; the last byte
must be NUL (binary zero).
3 = SHORT 16-bit (2-byte) unsigned integer.
4 = LONG 32-bit (4-byte) unsigned integer.
5 = RATIONAL Two LONGs: the first represents the numerator of a
fraction; the second, the denominator.
The value of the Count part of an ASCII field entry includes the NUL. If padding
is necessary, the Count does not include the pad byte. Note that there is no initial
“count byte” as in Pascal-style strings.
*/

unsigned TiffEncoder::GetTypeLen(unsigned nType)
{
	unsigned nLen=0;
	switch(nType) {
		case TIFF_TYPE_BYTE:
		case TIFF_TYPE_ASCII:
			nLen = 1;
			break;
		case TIFF_TYPE_SHORT:
			nLen = 2;
			break;
		case TIFF_TYPE_LONG:
			nLen = 4;
			break;
		case TIFF_TYPE_RATIONAL:
			// We set it to be 4 here instead of 8
			// because nNumVals is 2x nNumVals
			nLen = 4;
			break;
		default:
			assert(false);
			break;
	}
	return nLen;
}

// Use this if we are using external reference
void TiffEncoder::WriteIfdEntryMult(unsigned short nTag,unsigned short nType,unsigned nNumVals,unsigned* nVals)
{
	// Calculate total length so we can determine if the
	// values fit inside a DWORD
	unsigned	nTotalLen;
	bool		bInExtra=false;
	nTotalLen = nNumVals * GetTypeLen(nType);
	if (nTotalLen > 4) { bInExtra = true; }

	WriteVal16(nTag);
	WriteVal16(nType);
	WriteVal32((nType!=TIFF_TYPE_RATIONAL)?nNumVals:nNumVals/2);
	if (bInExtra) {
		WriteVal32(m_nPtrIfdExtra+m_nIfdExtraLen);
	}

	// Increment the number of IFD entries
	m_nNumIfd++;


	// Now start writing to IfdExtraBuf
	unsigned		nVal;
	std::uint8_t			nVal1;
	unsigned short	nVal2;


	for (unsigned nInd=0;nInd<nNumVals;nInd++) {
		nVal = nVals[nInd];
		nVal1 = static_cast<std::uint8_t>(nVal & 0xFF);
		nVal2 = static_cast<unsigned short>(nVal & 0xFFFF);
		switch (nType) {
			case TIFF_TYPE_BYTE:
				if (bInExtra) {
					WriteIfdExtraBuf8(nVal1);
				} else {
					WriteVal8(nVal1);
				}
				break;
			case TIFF_TYPE_ASCII:
				if (bInExtra) {
					WriteIfdExtraBuf8(nVal1);
				} else {
					WriteVal8(nVal1);
				}
				break;
			case TIFF_TYPE_SHORT:
				if (bInExtra) {
					WriteIfdExtraBuf16(nVal2);
				} else {
					WriteVal16(nVal2);
				}
				break;
			case TIFF_TYPE_LONG:
				if (bInExtra) {
					WriteIfdExtraBuf32(nVal);
				} else {
					WriteVal32(nVal);
				}
				break;
			case TIFF_TYPE_RATIONAL:
				// Expect two longs in array, so this gets
				// called twice per rational
				if (bInExtra) {
					WriteIfdExtraBuf32(nVal);
				} else {
					WriteVal32(nVal);
				}
				break;
			default:
				assert(false);
				break;
		}
	}

	// Do we need to pad?
	if ((!bInExtra) && (nTotalLen < 4)) {
		// Need to pad out with NULLs
		for (unsigned nPad=0;nPad<(4-nTotalLen);nPad++) {
			WriteVal8(0x00);
		}
	}


}


void TiffEncoder::WriteIfd(unsigned nSizeX,unsigned nSizeY,bool bModeYcc,bool bMode16b)
{
	assert(writer_);

	unsigned	anVals[16];

	bool		bPreCalcSaved;

	unsigned short	nFinalNumIfd;
	unsigned		nFinalIfdExtraLen;
	unsigned		nFinalPtrIfdStart;
	unsigned		nFinalPtrIfdExtra;
	unsigned		nFinalPtrIfdEnd;


	// Save the PreCalc mode
	bPreCalcSaved = m_bPreCalc;

	// Save the position of the start of IFD

	m_nPtrIfdExtra = 0;
	m_nIfdExtraLen = 0;

	assert(m_pIfdExtraBuf==nullptr);

	nFinalNumIfd = 0;
	nFinalPtrIfdStart = m_nPos;
	nFinalPtrIfdExtra = 0;
	nFinalPtrIfdEnd = 0;
	nFinalIfdExtraLen = 0;

	for (unsigned nPass=0;nPass<2;nPass++) {

		m_bPreCalc = (nPass == 0)?true:false;

		m_nPos = nFinalPtrIfdStart;

		m_nNumIfd = 0;
		m_nIfdExtraLen = 0;	// Number of bytes used in IfdExtra Buf

		// The following WriteIfdEntry calls will use "m_nPtrIfdExtra"
		// when any reference needs to be made. In PreCalc pass, these
		// will all be invalid as "m_nPtrIfdExtraStart" has not been
		// calculated until we finished the pass. In real pass, we
		// have calculated the "m_nPtrIfdExtraStart" and set up the
		// "m_nPtrIfdExtra" to begin there.
		if (!m_bPreCalc) {
			m_nPtrIfdExtra = nFinalPtrIfdExtra;

			// Allocate the IfdExtra buffer now that
			// we know how large it will be
			m_pIfdExtraBuf = std::make_unique<std::uint8_t[]>(nFinalIfdExtraLen);
			assert(m_pIfdExtraBuf);
		}
		// Number of Dir Entries
		WriteVal16(nFinalNumIfd);

		WriteIfdEntrySingle(TIFF_TAG_IMG_WIDTH,TIFF_TYPE_SHORT,nSizeX);
		WriteIfdEntrySingle(TIFF_TAG_IMG_HEIGHT,TIFF_TYPE_SHORT,nSizeY);
		anVals[0] = (bMode16b)?16:8;
		anVals[1] = (bMode16b)?16:8;
		anVals[2] = (bMode16b)?16:8;
		WriteIfdEntryMult(TIFF_TAG_BITS_PER_SAMP,TIFF_TYPE_SHORT,3,anVals);
		WriteIfdEntrySingle(TIFF_TAG_COMPRESSION,TIFF_TYPE_SHORT,1);
		unsigned nValPhotomInterp = (bModeYcc)?6:2;
		WriteIfdEntrySingle(TIFF_TAG_PHOTOM_INTERP,TIFF_TYPE_SHORT,nValPhotomInterp);

		WriteIfdEntrySingle(TIFF_TAG_STRIP_OFFSETS,TIFF_TYPE_SHORT,m_nPtrImg);	//?
		WriteIfdEntrySingle(TIFF_TAG_ORIENTATION,TIFF_TYPE_SHORT,1);
		WriteIfdEntrySingle(TIFF_TAG_SAMP_PER_PIX,TIFF_TYPE_SHORT,3);
		WriteIfdEntrySingle(TIFF_TAG_ROWS_PER_STRIP,TIFF_TYPE_SHORT,nSizeY);
		unsigned nBytePerPix = (bMode16b)?6:3;
		WriteIfdEntrySingle(TIFF_TAG_STRIP_BYTE_COUNTS,TIFF_TYPE_LONG,nSizeY*nSizeX*nBytePerPix);

		anVals[0]  =   72; anVals[1]  = 1; // 72 DPI
		WriteIfdEntryMult(TIFF_TAG_X_RESOLUTION,TIFF_TYPE_RATIONAL,2,anVals);
		WriteIfdEntryMult(TIFF_TAG_Y_RESOLUTION,TIFF_TYPE_RATIONAL,2,anVals);
		WriteIfdEntrySingle(TIFF_TAG_PLANAR_CONFIG,TIFF_TYPE_SHORT,1);
		WriteIfdEntrySingle(TIFF_TAG_RESOLUTION_UNIT,TIFF_TYPE_SHORT,2);	// Inches


		if (bModeYcc) {
			// Add the extra tags required
			anVals[0] = 299; anVals[1] = 1000;
			anVals[2] = 587; anVals[3] = 1000;
			anVals[4] = 114; anVals[5] = 1000;
			WriteIfdEntryMult(TIFF_TAG_YCC_COEFFS,TIFF_TYPE_RATIONAL,6,anVals);
			anVals[0] = 1;
			anVals[1] = 1;
			WriteIfdEntryMult(TIFF_TAG_YCC_SUBSAMP,TIFF_TYPE_SHORT,2,anVals);
			WriteIfdEntrySingle(TIFF_TAG_POSITIONING,TIFF_TYPE_SHORT,1);
		}

		// For YCC 8b: [0/1, 255/1,128/1, 255/1, 128/1, 255/1]
		if (!bModeYcc) {
			anVals[0]  = 0x00; anVals[1]  = 1; // R - Black
			anVals[2]  = 0xFF; anVals[3]  = 1; // R - White
			anVals[4]  = 0x00; anVals[5]  = 1; // G - Black
			anVals[6]  = 0xFF; anVals[7]  = 1; // G - White
			anVals[8]  = 0x00; anVals[9]  = 1; // B - Black
			anVals[10] = 0xFF; anVals[11] = 1; // B - White
		} else {
			anVals[0]  = 0x00; anVals[1]  = 1; // Y  - Black
			anVals[2]  = 0xFF; anVals[3]  = 1; // Y  - White
			anVals[4]  = 0x00; anVals[5]  = 1; // Cb - Black
			anVals[6]  = 0xFF; anVals[7]  = 1; // Cb - White
			anVals[8]  = 0x00; anVals[9]  = 1; // Cr - Black
			anVals[10] = 0xFF; anVals[11] = 1; // Cr - White
		}
		WriteIfdEntryMult(TIFF_TAG_REF_BLACK_WHITE,TIFF_TYPE_RATIONAL,12,anVals);

		// End of IFD
		WriteVal32(0x00000000);

		// Save the pointer to the start of extra IFD region
		nFinalPtrIfdExtra = m_nPos;

		// Save the count of # IFD entries
		nFinalNumIfd = m_nNumIfd;

		nFinalIfdExtraLen = m_nIfdExtraLen;

		// Now write out IFD Extra buffer
		if (m_nIfdExtraLen > 0) {
			if (!m_bPreCalc) {
				assert(m_pIfdExtraBuf);
			}

			for (unsigned nBufInd=0;nBufInd<m_nIfdExtraLen;nBufInd++) {
				// In PreCalc phase, fill with placeholder bytes
				std::uint8_t nVal1 = (m_bPreCalc)?0x00:m_pIfdExtraBuf[nBufInd];
				WriteVal8(nVal1);
			}
		}


		nFinalPtrIfdEnd = m_nPos;
		m_nPtrImg = nFinalPtrIfdEnd;

	}

	// Elininate the IFD Extra buffer
	if (m_pIfdExtraBuf) {
        m_pIfdExtraBuf.reset();
	}


	// Restore the PreCalc mode
	m_bPreCalc = bPreCalcSaved;

}



void TiffEncoder::EncodeBody(bool bModeYcc, bool bMode16b, const void* pBitmap, unsigned nSizeX, unsigned nSizeY)
{
    const auto* pBitmap8 = static_cast<const std::uint8_t*>(pBitmap);
    const auto* pBitmap16 = pBitmap8;

	unsigned	nIfdPtr;

	m_bPreCalc = false;
	m_nPos = 0;

	// This will get updated after pass 1 of WriteIfd()
	m_nPtrImg = 0;

	// TIFF Header
	WriteVal32(0x4D4D002A);

	// IFD Directory Ptr, place at start of file
	nIfdPtr = 8;
	WriteVal32(nIfdPtr);

	// IFD
	WriteIfd(nSizeX,nSizeY,bModeYcc,bMode16b);

	// Skip to start of image
	unsigned nPad;
	nPad = m_nPtrImg - m_nPos;
	for (unsigned nInd=0;nInd<nPad;nInd++) {
		WriteVal8(0x00);
	}

	// Image Data
	if (pBitmap) {
		// The pBitmap arrays have already been arranged into
		// file order, which is often reversed from memory (RGB)
		// sequence.
		if (!bMode16b) {
			Emit(pBitmap8,nSizeX*nSizeY*3*1);
			m_nPos += nSizeX*nSizeY*3*1;
		} else {
			Emit(pBitmap16,nSizeX*nSizeY*3*2);
			m_nPos += nSizeX*nSizeY*3*2;
		}

	}


	// If no image was loaded, then output a placeholder gradient image
	if (!pBitmap) {
		for (unsigned nIndY=0;nIndY<nSizeY;nIndY++) {
			for (unsigned nIndX=0;nIndX<nSizeX;nIndX++) {
				if (!bMode16b) {
					WriteVal8(0x00 + static_cast<std::uint8_t>(nIndX*32+nIndY*16));	// R
					WriteVal8(0x20 + static_cast<std::uint8_t>(nIndX*16+nIndY*16));	// G
					WriteVal8(0x80 + static_cast<std::uint8_t>(nIndX*8 +nIndY*16));	// B
				} else {
					WriteVal16(0x00 + static_cast<unsigned short>(nIndX*32+nIndY*16));	// R
					WriteVal16(0x20 + static_cast<unsigned short>(nIndX*16+nIndY*16));	// G
					WriteVal16(0x80 + static_cast<unsigned short>(nIndX*8 +nIndY*16));	// B
				}
			}
		}
	}




}
} // namespace jpegsnoop::forensic
