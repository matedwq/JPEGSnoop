// Independent video limits; image limits are never edited here.
#pragma once
#include "resource.h"
class CVideoRangeDlg : public CDialog {
public:
    explicit CVideoRangeDlg(CWnd* parent = nullptr);
    UINT minimumValue = 2048, maximumValue = 20;
    int minimumUnit = 0, maximumUnit = 3;
protected:
    BOOL OnInitDialog() override;
    void DoDataExchange(CDataExchange*) override;
    void OnOK() override;
};
