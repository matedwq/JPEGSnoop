// Actual native command-line shell with a binary observer, no registry writes.
#define NATIVE_APP_COMMAND_LINE 1
#include "NativeApplicationCommandLineObserver.inl"
int wmain(int argc, wchar_t** argv) {
    try { return RunCommandObservation(argc, argv); }
    catch (const std::exception& error) { std::fprintf(stderr, "%s\n", error.what()); return 214; }
}
