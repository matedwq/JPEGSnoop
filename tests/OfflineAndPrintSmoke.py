"""Static audit of legacy network call paths and the removed print UI."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")
app = (root / "source/JPEGsnoop.cpp").read_text(encoding="utf-8-sig")
view = (root / "source/JPEGsnoopView.cpp").read_text(encoding="utf-8-sig")
config = (root / "source/SnoopConfig.cpp").read_text(encoding="utf-8-sig")
head = (root / "source/snoop.h").read_text(encoding="utf-8-sig")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")

menus = resource.split("IDR_MAINFRAME MENU", 1)[1].split("// Accelerator", 1)[0]
assert not re.search(r'MENUITEM\s+"[^"\r\n]*Print', menus, re.I)
assert "BUTTON      ID_FILE_PRINT" not in resource
assert not re.search(r'"P",\s*ID_FILE_PRINT', resource)
assert not re.search(r'ON_COMMAND\(ID_FILE_PRINT', view)
assert not re.search(r'ON_COMMAND\(ID_FILE_PRINT_SETUP', app)
assert 'VALUE "FileVersion", "1.8.6.5.2"' in resource

# The remaining HTTP expressions must be inaccessible in a compiled build.
assert '#define WWW_WININET' not in re.sub(r'//[^\r\n]*', '', head)
assert '#define WWW_WINHTTP' not in re.sub(r'//[^\r\n]*', '', head)
assert 'Wininet.lib' not in project
assert 'CheckUpdates(false)' not in app
assert 'm_pAppConfig->bUpdateAuto = false' in app
assert 'bUpdateAuto = false' in config
assert 'bDbSubmitNet = false' in config
check_updates = app.split("void CJPEGsnoopApp::CheckUpdates(bool bForceNow)", 1)[1]
check_updates = check_updates.split("bool CJPEGsnoopApp::CheckUpdatesWww()", 1)[0]
assert re.search(r'\breturn;[^\n]*\n#if 0', check_updates)
check_web = app.split("bool CJPEGsnoopApp::CheckUpdatesWww()", 1)[1]
assert re.search(r'\breturn false;[^\n]*\n#if 0', check_web)
assert 'MENUITEM "Check for Updates...' not in resource
assert 'IDC_DBSUBMIT_NET' not in resource.split("IDD_SETTINGSDLG DIALOGEX", 1)[1].split("IDD_TERMSDLG DIALOGEX", 1)[0]
print("Offline/Print: no automatic updates, legacy signature POST or print commands")
