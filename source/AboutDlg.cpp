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
    CString license(kAboutLicense);
    license.Replace(_T("\n"), _T("\r\n"));
    auto* edit = static_cast<CEdit*>(GetDlgItem(IDC_ABOUT_LICENSE));
    edit->SetWindowText(license);
    edit->SetSel(0, 0);
    edit->LineScroll(-edit->GetFirstVisibleLine());
    GetDlgItem(IDOK)->SetFocus();
    return FALSE;
}
