// UI-thread notifications from the JPEGsnoop batch worker (GPL-2.0-or-later).
// Heap-allocated payload ownership transfers to the receiving window when
// PostMessage succeeds. The UI thread deletes each payload after use.
#pragma once

#define WM_JPEGSNOOP_BATCH_PROGRESS (WM_APP + 151)
#define WM_JPEGSNOOP_BATCH_FINISHED (WM_APP + 152)

struct CBatchProgressNotice
{
	unsigned current;
	unsigned total;
	bool finishedFile;
	bool diagnostic;
	CString filename;
};

struct CBatchFinishedNotice
{
	bool success;
	bool stopped;
	CString error;
};
