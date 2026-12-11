# JPEGsnoop Modern 1.8.6.8

A portable native C++ application for forensic JPEG analysis and recovery of embedded, deleted or damaged image and video data from input files and disk-image byte streams.

## Features

- JPEG forensic inspection, compression signatures, EXIF, DICOM metadata, marker and entropy analysis.
- Independent modern and legacy JPEG recovery engines, with optional automatic repair.
- Recursive batch extraction, configurable format filters, independent image/video export size limits and 1–128 workers.
- Images: JPEG, PNG/APNG, BMP, WebP, TIFF/BigTIFF, GIF, HEIC/HEIF/AVIF, JPEG 2000, JPEG XL, PSD/PSB.
- Camera RAW: DNG, NEF, CR2, CR3, ARW, RAF, ORF, RW2, PEF and SRW.
- Video: MP4/MOV, MKV/WebM, AVI/OpenDML, MPEG-TS/PS, FLV, ASF/WMV and IVF. Recognized video ranges can be exported in ordered parts and joined with the included utility.
- CR3 container boundary recovery, preservation of plausible truncated media, and AVX2 acceleration on supported AMD64 processors.
- Compact built-in signature database, indexed DICOM lookup, offline operation and a native About dialog containing the complete GPL license.

## Downloads

- **AMD64 (x64):** Windows 10/11.
- **ARM64:** native Windows on ARM.
- **Portable ZIPs:** executable, license, documentation and video-part joining utility.
- **Source ZIP:** matching clean production source, project files, dependency headers and build instructions.
- **SHA256SUMS.txt:** SHA-256 verification for every distributed file.

Recovery depends on the surviving source structure. Recognition is not a guarantee of full pixel/frame decoding. Optional codecs may be needed for some formats.

Licensed under GNU GPL v2 or later. Original JPEGsnoop by Calvin Hass; modern version by matedwq.
