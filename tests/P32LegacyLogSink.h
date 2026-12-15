// Test-only document sink for compiling the UNCHANGED legacy DocLog.cpp.
// Real MFC CString, CDocument, CStringArray, CUIntArray and CStdioFile remain.
// This replaces only the GUI destination; it is not a frontend parity test.
#pragma once

#include "stdafx.h"
#include "snoop.h"

#include <cstddef>
#include <cstdint>

#define DOCLOG_MAX_LINES 30000

class CJPEGsnoopDoc : public CDocument {
public:
    void* observer = nullptr;
    void (*receive)(void*, const wchar_t*, std::size_t, std::uint32_t) = nullptr;

    int AppendToLog(CString text, COLORREF color) {
        if (receive) receive(observer, text.GetString(),
            static_cast<std::size_t>(text.GetLength()), static_cast<std::uint32_t>(color));
        return 0;
    }
};
