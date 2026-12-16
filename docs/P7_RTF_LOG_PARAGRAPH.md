# P7 log terminal-paragraph compatibility

The corrected ordinary-controller check in
[run 49771138078](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078)
completed all four editing modes on AMD64 and ARM64. It still failed strict
A/B comparison. The retained RTF save contains one specific product difference,
separate from the recorded common-Shell environment differences.

## Retained output evidence

Both architectures produced the same respective original and native bytes:

| Product | RTF bytes | SHA-256 |
| --- | ---: | --- |
| Frozen original, version declaration aligned to .9 | 1976 | `05841826cd04e208fe53beee297c59c53eef998a7064c35a019caf7426bcce7f` |
| First final ordinary native EXE | 1972 | `f5ae239df7864bb30956d8da1d50c1121dcba60baef04dc4582808813fd3eac5` |

The original has exactly four additional bytes, `\cf1`, at zero-based offsets 1962-1965,
immediately before the last empty paragraph. Every preceding and following
byte is identical. The retained color table maps this entry to RGB(1,1,255),
the first DQT report heading. All document text, title and modified-state
observations match. The output difference remains a failure.

The raw files are `original/edit-save-as/outputs/edited-document.jpg` and the
corresponding `native/` file; this inherited Save changes route emits RTF
despite the selected filename suffix. They are retained in the following
verified full evidence ZIPs:

| Architecture | ZIP bytes | ZIP SHA-256 |
| --- | ---: | --- |
| AMD64 | 57000446 | `a4bf9643e86d5ca684f610a30a77504ae2b49b3c0a368833a06bb0fffbc9908d` |
| ARM64 | 73240144 | `9fd9f8ea50ffaf50bb113c7e12f0938e0f0786eaf76bf49723eccf6bb3cea453` |

## Source correction and required verification

The frozen `CJPEGsnoopDoc::AppendToLog` and `InsertQuickLog` both select from
the current `GetWindowTextLength()` through document end (`-1`) before setting
the first fragment's character format. Native `MainFrame::AppendLog` instead
used `{-1,-1}`, collapsing the selection directly to the insertion point.

The native implementation now uses the exact inherited selection range,
`{GetWindowTextLengthW(log_), -1}`. This preserves the original operation on
the document's terminal paragraph. It leaves fragment text, colors, stream
flags, replacement logic and file transactions unchanged. Saved RTF bytes are
not rewritten or normalized, and the existing strict output comparator stays
unchanged.

The final-paragraph explanation is consistent with the observed sole color
control-word difference; it must be verified on Windows. Because `MainFrame.cpp`
is one of the 16 P43-bound production files, the old P43 evidence cannot qualify
this changed file. Fresh complete P43 original/native observations and an
independent replay are required, followed by the actual ordinary application's
RTF save comparison and the complete final candidate workflow. No earlier
failure is relabelled and no Stable publication is authorized by this change.
