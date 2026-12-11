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
#include "JPEGsnoop.h"
#include "AboutDlg.h"
#include "AboutLicense.h"
#include <cstring>

namespace {
bool DecodeAboutLicense(CString& result)
{
    const unsigned char* p = kAboutLicensePacked;
    const unsigned char* const end = p + sizeof(kAboutLicensePacked);
    char plain[kAboutLicenseBytes + 1];
    unsigned used = 0;
    const auto length = [&](unsigned n, unsigned& value) {
        value = n;
        if (n == 15) {
            unsigned part;
            do {
                if (p == end) return false;
                part = *p++;
                if (value > kAboutLicenseBytes - part) return false;
                value += part;
            } while (part == 255);
        }
        return true;
    };
    while (p != end) {
        const unsigned token = *p++;
        unsigned count;
        if (!length(token >> 4, count) || count > kAboutLicenseBytes - used ||
            count > static_cast<unsigned>(end - p)) return false;
        std::memcpy(plain + used, p, count);
        p += count;
        used += count;
        if (p == end) break;
        if (end - p < 2) return false;
        const unsigned offset = p[0] | (static_cast<unsigned>(p[1]) << 8);
        p += 2;
        if (!offset || offset > used || !length(token & 15, count) ||
            kAboutLicenseBytes - used < 4 || count > kAboutLicenseBytes - used - 4) return false;
        count += 4;
        while (count--) {
            plain[used] = plain[used - offset];
            ++used;
        }
    }
    if (used != kAboutLicenseBytes) return false;
    plain[used] = 0;
    auto* wide = result.GetBuffer(static_cast<int>(used));
    for (unsigned i = 0; i < used; ++i)
        wide[i] = static_cast<TCHAR>(static_cast<unsigned char>(plain[i]));
    result.ReleaseBuffer(static_cast<int>(used));
    return true;
}
}

CAboutDlg::CAboutDlg() : CDialog(IDD_ABOUTBOX) {}

BOOL CAboutDlg::OnInitDialog()
{
    CDialog::OnInitDialog();
#if defined(_M_ARM64)
    const TCHAR* architecture = _T("ARM64");
#elif defined(_M_X64)
    const TCHAR* architecture = _T("AMD64");
#else
    const TCHAR* architecture = _T("x86");
#endif
    CString version;
    version.Format(_T("Version %s (%s)"), VERSION_STR, architecture);
    SetDlgItemText(IDC_VER_NUM, version);
    CString license;
    if (!DecodeAboutLicense(license)) license = _T("License text unavailable. See LICENSE.txt.");
    license.Replace(_T("\n"), _T("\r\n"));
    auto* edit = static_cast<CEdit*>(GetDlgItem(IDC_ABOUT_LICENSE));
    edit->SetWindowText(license);
    edit->SetSel(0, 0);
    edit->LineScroll(-edit->GetFirstVisibleLine());
    GetDlgItem(IDOK)->SetFocus();
    return FALSE;
}
