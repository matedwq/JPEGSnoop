# JPEGsnoop Modern 1.8.6.6

Windows x64 and ARM64 utility for JPEG analysis and recovery of images and videos. JPEGsnoop by Calvin Hass. Modern build by **matedwq**. See [GPL license](LICENSE.txt) and [acknowledgements](README-FILES.txt).

- Main / RAW / Video selection; independent Video Export Range dialog.
- Image export defaults to **2048 bytes–200 MiB**.
- Video export defaults to **2048 bytes–20 GiB per contiguous part**, with a part manifest and PowerShell joining tool.
- H.264/H.265 and popular video containers, including AV1/VP9 inside supported containers.

Download the executable and source from [GitHub Releases](https://github.com/matedwq/JPEGSnoop/releases/latest). To build, run `./Build_1.8.6.6.ps1` in the x64 Developer PowerShell for Visual Studio 2022 with MFC/ATL and the Windows SDK installed. Optional HEIC/HEIF/AVIF pixel verification is described in [codec setup](third_party/libheif/README.md).

[Release notes and video recovery instructions in Russian](CHANGES_1.8.6.6_RU.md).

For Windows on ARM, select **ARM64** in the solution. Install the Visual Studio
ARM64 C++ and MFC/ATL components, the Windows SDK, CMake and Ninja. In Developer
PowerShell targeting ARM64, run `./Build_1.8.6.6.ps1 -Platform ARM64`. The EXE
is written to `ARM64/Release/JPEGsnoop-1.8.6.6-ARM64.exe`. The build compiles
static libwebp 1.6.0 for ARM64 from its verified upstream source archive.
