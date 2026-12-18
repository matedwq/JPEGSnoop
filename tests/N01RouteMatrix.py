"""Reviewed source anchors and operation-level dependency map for exact Stable."""
import json
from pathlib import Path
from N01DependencyCensus import STABLE, QUALIFIED, git, info

# Each row records structural extraction separately from pixel validation.
# "potential" means reachable source route, not an observed runtime call.
ROUTES=[
 ('JPEG','Batch integrity / repair','N1.2','Native marker/entropy forensic analysis and recovery; WIC complete-row acceptance',
  [('source/native_app/Batch.cpp','modernjpeg::AnalyzeIntegrity'),('source/JpegIntegrity.cpp','CoCreateInstance(CLSID_WICImagingFactory'),('source/JpegRepair.cpp','result.after.decoderAcceptedAllRows')],['WIC']),
 ('JPEG','Preview / JPEG export','N1.2','Native forensic decoder and byte export; separate from integrity WIC',
  [('source/native_app/Document.cpp','forensic::JpegDecoder'),('source/native_app/Document.cpp','decoder_->ExportJpegDo')],[]),
 ('PNG/APNG','Batch validation / repair','N1.1','Native FULL_DECODE when admitted; default-frame WIC fallback and repair revalidation',
  [('source/native_app/Batch.cpp','ValidationFamily::png'),('source/PngRecovery.cpp','CLSID_WICImagingFactory'),('source/PngRecovery.cpp','WIC verified default frame only')],['WIC']),
 ('WebP','Batch validation / repair','N1.3/N1.4','Native still/animation validation first; static bundled libwebp/demux; WIC alternate build branch',
  [('source/native_app/Batch.cpp','ValidationFamily::webp'),('source/WebpRecovery.cpp','WebPAnimDecoderNew'),('source/WebpRecovery.cpp','WebPDecodeRGBAInto'),('source/native_runtime/CMakeLists.txt','WEBP_BUNDLED_CODEC')],['libwebp','libwebpdemux']),
 ('TIFF/BigTIFF','Batch validation / repair','N2.1','Native indexed graph and raster validation; WIC first-image and repair checks remain',
  [('source/native_app/Batch.cpp','ValidationFamily::tiff'),('source/native_app/ImageValidation.cpp','codecs::tiff_pages::validate_all'),('source/TiffDngRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('TIFF','GUI export','N4.3','Native TIFF writer; not evidence of complete TIFF input decoding',
  [('source/native_app/Document.cpp','forensic::TiffEncoder encoder'),('source/native_forensic/TiffExport.cpp','TiffEncoder::Encode')],[]),
 ('DNG','Batch validation / repair','N2.2','Excluded from native TIFF admission; existing TIFF/DNG verifier and WIC',
  [('source/native_app/Batch.cpp','image.inspection.dng ? ValidationFamily::excluded'),('source/TiffDngRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('Camera RAW','Batch validation / repair','N2.2','Native RAW structural recovery, WIC pixel verification if installed; no complete sensor decoder claim',
  [('source/native_app/Batch.cpp','modernraw::VerifyImage'),('source/CameraRawRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('HEIF/HEIC/AVIF','Batch validation / repair','N3','Native BMFF structural recovery; WIC first, optional local libheif fallback',
  [('source/native_app/Batch.cpp','modernheif::VerifyImage'),('source/HeifAvifRecovery.cpp','DecodeWithBuiltin(path)'),('source/HeifBuiltinDecoder.cpp','LoadLibraryExW'),('source/HeifBuiltinDecoder.cpp','heif_decode_image')],['WIC','optional libheif']),
 ('BMP/GIF','Batch validation / repair','N1.1','Qualified native raster/frame validation; original WIC verifier for excluded or resource-limited paths',
  [('source/native_app/Batch.cpp','ValidationFamily::bmp'),('source/native_app/Batch.cpp','ValidationFamily::gif'),('source/ExtraImageRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('PSD/PSB','Batch validation / repair','N2.3','Native merged image decode with conservative partial status; original WIC route remains',
  [('source/native_app/Batch.cpp','ValidationFamily::psd'),('source/native_app/ImageValidation.cpp','codecs::psd::decode_merged'),('source/ExtraImageRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('JP2/J2K/JXL','Batch validation / repair','N4.1/N4.2','Native structural extraction; excluded from native pixel validation; WIC if installed',
  [('source/native_app/Batch.cpp','ValidationFamily::psb : ValidationFamily::excluded'),('source/ExtraImageRecovery.cpp','CLSID_WICImagingFactory')],['WIC']),
 ('All admitted native families','Fallback admission','N0.2/N5.1','Only FULL_DECODE bypasses original verifier; single active decoder, bounded inputs and work',
  [('source/native_app/ImageValidation.h','MaximumNativeConcurrency = 1'),('source/native_app/ImageValidation.h','result.native.Complete()'),('source/native_app/ImageValidation.h','std::forward<OriginalVerifier>(original)()'),('source/native_app/ImageValidation.cpp','Native admission busy')],['family-specific original verifier']),
 ('WebP','Build restoration','N1.4/N6.1','AMD64 bundled archives; ARM64 pinned external source build; libsharpyuv listed, no public linked modules in selected maps',
  [('source/native_runtime/CMakeLists.txt','libwebp libwebpdemux libsharpyuv'),('Restore_WebP.ps1','libwebp-1.6.0.tar.gz')],['libwebp build inputs'])
]
def matrix(static):
    assert static['status']=='PASS_STATIC_AND_RETAINED_DISPATCH_CENSUS'
    assert static['stable_commit']==STABLE and static['qualified_commit']==QUALIFIED
    rows=[]
    for family,operation,stage,description,anchors,deps in ROUTES:
        evidence=[]
        for path,needle in anchors:
            raw=git('show',STABLE+':'+path)
            assert info(raw)==static['source']['source_files'][path]
            matches=[i for i,line in enumerate(raw.decode('utf-8-sig',errors='replace').splitlines(),1) if needle in line]
            assert matches,(path,needle)
            evidence.append({'path':path,'needle':needle,'lines':matches})
        rows.append({'family':family,'operation':operation,'stage':stage,'route':description,
                     'dependencies':deps,'source_anchors':evidence,'evidence_scope':'reviewed source; not proof of every live call'})
    linked={}
    for arch,v in static['architectures'].items():
        mods=v['webp_linked_modules']
        linked[arch]={'libwebp':len([m for m in mods if m.startswith('libwebp:')]),
                      'libwebpdemux':len([m for m in mods if m.startswith('libwebpdemux:')]),
                      'native_webp_and_recovery':len([m for m in mods if m.startswith('Jpegsnoop')]),
                      'sharpyuv_public_modules':v['sharpyuv_linked_modules'],
                      'native_harness_cases':v['retained_harness_validation']['cases'],
                      'workers128':v['retained_harness_validation']['workers128']}
    return {'status':'PASS_REVIEWED_ROUTE_MATRIX','rows':rows,'selected_link_and_harness_evidence':linked,
            'limitations':['A linked object is not a call trace. WIC may load through COM despite no direct PE import.',
            'All extraction/repair routes still use the exact published product; no deletion approved.',
            'Individual installed codec, profile and rare variant coverage is deferred to the corresponding codec stage.']}
