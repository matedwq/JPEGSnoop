// JPEGsnoop Modern - transactional, no-overwrite streaming export.
// GPL-2.0-or-later. A recovered file becomes visible under its final name
// only after its bytes have been copied, flushed, and the writer closed.
#pragma once

#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cwchar>
#include <limits>
#include <memory>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <sys/types.h>
#include <unistd.h>
#endif

namespace safeexport {
namespace detail {
using File = std::unique_ptr<FILE, int(*)(FILE*)>;

inline File OpenNew(const std::wstring& path, int& error)
{
	FILE* handle = nullptr;
#ifdef _WIN32
	error = static_cast<int>(_wfopen_s(&handle, path.c_str(), L"wbx"));
#else
	const std::string narrow(path.begin(), path.end());
	handle = std::fopen(narrow.c_str(), "wbx");
	error = handle ? 0 : errno;
#endif
	return File(handle, &std::fclose);
}

inline void Delete(const std::wstring& path)
{
#ifdef _WIN32
	_wremove(path.c_str());
#else
	const std::string narrow(path.begin(), path.end());
	std::remove(narrow.c_str());
#endif
}

inline bool Seek(FILE* source, std::uint64_t at)
{
	// Win32 headers define min/max macros in legacy MFC translation units.
	if (at > static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)()))
		return false;
#ifdef _WIN32
	return _fseeki64(source, static_cast<__int64>(at), SEEK_SET) == 0;
#else
	return fseeko(source, static_cast<off_t>(at), SEEK_SET) == 0;
#endif
}

inline std::wstring CandidateName(const std::wstring& wanted, unsigned attempt)
{
	if (!attempt) return wanted;
	wchar_t suffix[24] = {};
#ifdef _WIN32
	swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
	std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
	std::wstring candidate(wanted);
	const std::size_t slash = candidate.find_last_of(L"\\/");
	const std::size_t dot = candidate.find_last_of(L'.');
	candidate.insert(dot == std::wstring::npos ||
		(slash != std::wstring::npos && dot < slash) ? candidate.size() : dot,
		suffix);
	return candidate;
}

inline bool Publish(const std::wstring& temporary, const std::wstring& finalName,
	bool& alreadyExists)
{
#ifdef _WIN32
	if (::MoveFileExW(temporary.c_str(), finalName.c_str(), MOVEFILE_WRITE_THROUGH))
		return true;
	const DWORD error = ::GetLastError();
	// When a previous result is open for reading, Windows may return
	// ACCESS_DENIED rather than ALREADY_EXISTS for the same collision.
	alreadyExists = error == ERROR_FILE_EXISTS || error == ERROR_ALREADY_EXISTS ||
		(error == ERROR_ACCESS_DENIED &&
		::GetFileAttributesW(finalName.c_str()) != INVALID_FILE_ATTRIBUTES);
	return false;
#else
	const std::string from(temporary.begin(), temporary.end());
	const std::string to(finalName.begin(), finalName.end());
	if (::link(from.c_str(), to.c_str()) == 0) {
		::unlink(from.c_str());
		return true;
	}
	alreadyExists = errno == EEXIST;
	return false;
#endif
}
} // namespace detail

inline bool CopyRange(FILE* source, std::uint64_t start, std::uint64_t bytes,
	const std::wstring& wanted, std::wstring& written)
{
	written.clear();
	if (!source || !bytes || !detail::Seek(source, start)) return false;
	// Temporary files are in the SAME directory and have no image extension.
	// Even if the process crashes, an unfinished .writing file cannot be
	// mistaken for a complete .jpg/.webp/.dng/etc.
	std::wstring temporary;
	detail::File output(nullptr, &std::fclose);
	for (unsigned n = 0; n < 1000000; ++n) {
		const std::wstring candidate = wanted + L".writing." +
			std::to_wstring(n);
		int error = 0;
		output = detail::OpenNew(candidate, error);
		if (output) { temporary = candidate; break; }
		if (error != EEXIST) return false;
	}
	if (!output) return false;
	std::vector<unsigned char> buffer(1024 * 1024);
	bool okay = true;
	while (bytes) {
		const std::size_t take = static_cast<std::size_t>(
			std::min<std::uint64_t>(bytes, buffer.size()));
		if (std::fread(buffer.data(), 1, take, source) != take ||
			std::fwrite(buffer.data(), 1, take, output.get()) != take) {
			okay = false;
			break;
		}
		bytes -= take;
	}
	if (okay) okay = std::fflush(output.get()) == 0;
	FILE* handle = output.release();
	if (std::fclose(handle) != 0) okay = false;
	if (!okay) { detail::Delete(temporary); return false; }
	for (unsigned n = 0; n < 1000000; ++n) {
		const std::wstring candidate = detail::CandidateName(wanted, n);
		bool exists = false;
		if (detail::Publish(temporary, candidate, exists)) {
			written = candidate;
			return true;
		}
		if (!exists) break;
	}
	detail::Delete(temporary);
	return false;
}
} // namespace safeexport
