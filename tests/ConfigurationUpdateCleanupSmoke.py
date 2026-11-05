"""Verify that obsolete software update options are not shown or executed.

This is a source-level smoke test; the MFC resource is built on Windows.
"""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")
settings = (root / "source/SettingsDlg.cpp").read_text(encoding="utf-8-sig")
terms = (root / "source/TermsDlg.cpp").read_text(encoding="utf-8-sig")
app = (root / "source/JPEGsnoop.cpp").read_text(encoding="utf-8-sig")
config = (root / "source/SnoopConfig.cpp").read_text(encoding="utf-8-sig")

configuration = resource.split("IDD_SETTINGSDLG DIALOGEX", 1)[1].split("IDD_TERMSDLG DIALOGEX", 1)[0]
license_dialog = resource.split("IDD_TERMSDLG DIALOGEX", 1)[1].split("IDD_UPDATEAVAILDLG DIALOGEX", 1)[0]
assert 'GROUPBOX        "Software Updates"' not in configuration
assert 'Automatically check for updates' not in configuration
assert 'IDC_UPDATE_CHK_DAYS' not in configuration
assert '"Processing Options"' not in configuration
assert 'IDC_REPROCESS_AUTO' not in configuration
assert 'IDC_DBSUBMIT_NET' not in configuration
assert '"Report Settings"' in configuration
assert '"Help"' in configuration
assert '"Directory for User Database"' in configuration
assert '"Software Updates:"' not in license_dialog
assert 'IDC_UPDATE_AUTO,' not in license_dialog
assert 'DDX_Check(pDX, IDC_UPDATE_CHK' not in settings
assert 'DDX_Text(pDX, IDC_UPDATE_CHK_DAYS' not in settings
assert 'DDX_Check(pDX, IDC_REPROCESS_AUTO' not in settings
assert 'DDX_Check(pDX, IDC_DBSUBMIT_NET' not in settings
assert 'DDX_Check(pDX, IDC_UPDATE_AUTO' not in terms
assert 'CheckUpdates(false)' not in app
assert 'm_pAppConfig->bUpdateAuto = false' in app
assert 'bUpdateAuto = false' in config
assert 'MENUITEM "Check for Updates...' not in resource
assert '"FileVersion", "1.8.6.5.2"' in resource
print("Configuration cleanup passed: Processing / Software Updates hidden and disabled")
