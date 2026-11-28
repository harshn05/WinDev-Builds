/*
    WinDev Portable Launcher
    ------------------------

    A lightweight native Windows launcher for the WinDev environment.

    Main responsibilities:
      1. Determine the directory containing WinDev.exe.
      2. Extract embedded CMD scripts from the executable resources.
      3. Display a terminal selection menu.
      4. Launch the selected CMD script using the Windows command processor.
      5. Exit after the selected terminal launch script returns.

    Embedded resources:
      101 -> WinDev.cmd
      102 -> WinDev-ConEmu.cmd
      103 -> WinDev-Alacritty.cmd

    The CMD files are embedded as RCDATA resources during compilation.
    They are extracted into the same directory as WinDev.exe at runtime.

    This allows the launcher to be distributed without requiring the
    three CMD scripts as separate files.
*/

// Minimize the number of Windows headers and avoid common macro conflicts.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <array>
#include <conio.h>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>


namespace {

// -----------------------------------------------------------------------------
// Embedded resource definitions
// -----------------------------------------------------------------------------

// Describes one CMD script embedded in the executable.
//
// resourceId : Numeric resource identifier defined in WinDevLauncher.rc.
// fileName   : Name to use when extracting the resource to disk.
struct EmbeddedFile {
    int resourceId;
    const wchar_t* fileName;
};

// Mapping between Windows resource IDs and the corresponding CMD filenames.
//
// These IDs must match the identifiers defined in WinDevLauncher.rc.
constexpr std::array<EmbeddedFile, 3> kFiles{{
    {101, L"WinDev.cmd"},
    {102, L"WinDev-ConEmu.cmd"},
    {103, L"WinDev-Alacritty.cmd"},
}};


// -----------------------------------------------------------------------------
// Path utilities
// -----------------------------------------------------------------------------

// Returns the directory containing the currently running executable.
//
// GetModuleFileNameW():
//   Retrieves the full path of the executable associated with the current
//   process.
//
// The returned path includes the executable filename, so we remove the
// filename and retain only its parent directory.
//
// Example:
//   C:\WinDev\WinDev.exe
//   becomes
//   C:\WinDev
//
// A large buffer is used to accommodate long Windows paths.
std::wstring GetExeDirectory() {
    std::vector<wchar_t> buffer(32768);

    DWORD length = GetModuleFileNameW(
        nullptr,
        buffer.data(),
        static_cast<DWORD>(buffer.size())
    );

    // A return value of zero indicates failure.
    // A value greater than or equal to the buffer size indicates truncation.
    if (length == 0 || length >= buffer.size()) {
        throw std::wstring(L"GetModuleFileNameW failed. Error: ") +
              std::to_wstring(GetLastError());
    }

    std::wstring path(buffer.data(), length);

    // Locate the final directory separator.
    const auto slash = path.find_last_of(L"\\/");

    if (slash == std::wstring::npos) {
        throw std::wstring(L"Could not determine the executable directory.");
    }

    // Return the directory portion, excluding the executable filename.
    return path.substr(0, slash);
}


// Combines a directory path with a filename.
//
// Example:
//   JoinPath(L"C:\\WinDev", L"WinDev.cmd")
//
//   Returns:
//   C:\WinDev\WinDev.cmd
std::wstring JoinPath(
    const std::wstring& directory,
    const wchar_t* fileName
) {
    return directory + L"\\" + fileName;
}


// -----------------------------------------------------------------------------
// Embedded resource extraction
// -----------------------------------------------------------------------------

// Extracts one embedded RCDATA resource to a destination file.
//
// The resource is stored inside the executable and is accessed through the
// Windows resource management API.
//
// Extraction steps:
//
//   1. FindResourceW() locates the resource using its numeric ID.
//   2. LoadResource() loads the resource into memory.
//   3. SizeofResource() retrieves its size in bytes.
//   4. LockResource() provides a pointer to the resource data.
//   5. CreateFileW() creates or overwrites the destination file.
//   6. WriteFile() writes the embedded data to disk.
//
// Returns true on success, false on failure.
bool ExtractResource(
    int resourceId,
    const std::wstring& destination
) {
    // Get a handle to the current executable module.
    HMODULE module = GetModuleHandleW(nullptr);

    // Locate the resource.
    //
    // RT_RCDATA identifies a user-defined binary resource.
    HRSRC resource = FindResourceW(
        module,
        MAKEINTRESOURCEW(resourceId),
        RT_RCDATA
    );

    if (!resource) {
        std::wcerr << L"[WinDev] Resource not found: " << resourceId
                   << L" (error " << GetLastError() << L")\n";
        return false;
    }

    // Load the resource into memory.
    HGLOBAL loaded = LoadResource(module, resource);

    if (!loaded) {
        std::wcerr << L"[WinDev] Could not load resource: "
                   << resourceId << L"\n";
        return false;
    }

    // Determine the resource size and obtain a pointer to its contents.
    const DWORD size = SizeofResource(module, resource);
    const void* data = LockResource(loaded);

    if (!data || size == 0) {
        std::wcerr << L"[WinDev] Empty or invalid resource: "
                   << resourceId << L"\n";
        return false;
    }

    // Create the destination file.
    //
    // CREATE_ALWAYS means:
    //   - Create the file if it does not exist.
    //   - Overwrite it if it already exists.
    //
    // Sharing is disabled while this file handle is open.
    HANDLE file = CreateFileW(
        destination.c_str(),
        GENERIC_WRITE,
        0,
        nullptr,
        CREATE_ALWAYS,
        FILE_ATTRIBUTE_NORMAL,
        nullptr
    );

    if (file == INVALID_HANDLE_VALUE) {
        std::wcerr << L"[WinDev] Cannot write " << destination
                   << L" (error " << GetLastError() << L")\n";
        return false;
    }

    // Write the resource bytes to the destination file.
    DWORD written = 0;

    const BOOL ok = WriteFile(
        file,
        data,
        size,
        &written,
        nullptr
    );

    // Save the error code before closing the file handle.
    const DWORD writeError = ok ? ERROR_SUCCESS : GetLastError();

    CloseHandle(file);

    // Verify both the WriteFile() result and the number of bytes written.
    if (!ok || written != size) {
        std::wcerr << L"[WinDev] Failed writing " << destination
                   << L" (error " << writeError << L")\n";
        return false;
    }

    return true;
}


// Extracts all embedded CMD scripts into the executable's directory.
//
// Every resource is extracted using the mapping defined in kFiles.
//
// The scripts are placed beside WinDev.exe so that their existing relative
// path logic, including %~dp0, continues to work without modification.
bool ExtractAll(const std::wstring& root) {

    // Extract each embedded script.
    for (const auto& item : kFiles) {

        // Construct the destination path.
        const std::wstring destination = JoinPath(
            root,
            item.fileName
        );

        // Stop immediately if any extraction fails.
        if (!ExtractResource(item.resourceId, destination)) {
            return false;
        }
    }

    std::wcout << L"[WinDev] Embedded CMD files extracted to:\n"
               << L"         " << root << L"\n";

    return true;
}


// -----------------------------------------------------------------------------
// CMD process execution
// -----------------------------------------------------------------------------

// Launches a CMD script using the Windows command processor.
//
// Parameters:
//   root       : WinDev installation/root directory.
//   scriptName : Name of the CMD script to execute.
//
// Process configuration:
//
//   Executable:
//     %SystemRoot%\System32\cmd.exe
//
//   Command line:
//     cmd.exe /d /c ""C:\WinDev\WinDev.cmd""
//
//   Working directory:
//     WinDev root directory.
//
// /d disables AutoRun commands configured for CMD.
// /c executes the specified command and terminates the command processor.
//
// The launcher waits for the CMD process to finish before returning.
//
// Returns the exit code of the launched process.
DWORD LaunchBatch(
    const std::wstring& root,
    const wchar_t* scriptName
) {

    // Locate the Windows system directory.
    //
    // This avoids relying on PATH to find cmd.exe.
    wchar_t systemDirectory[MAX_PATH]{};

    const UINT systemLength = GetSystemDirectoryW(
        systemDirectory,
        MAX_PATH
    );

    if (systemLength == 0 || systemLength >= MAX_PATH) {
        std::wcerr << L"[WinDev] GetSystemDirectoryW failed.\n";
        return 1;
    }

    // Construct the absolute paths of cmd.exe and the selected script.
    const std::wstring cmdExe =
        std::wstring(systemDirectory) + L"\\cmd.exe";

    const std::wstring script = JoinPath(root, scriptName);

    // Construct the command line.
    //
    // The double quotes surrounding the script path are intentional.
    // They allow paths containing spaces to be handled correctly by CMD.
    //
    // Result:
    //   cmd.exe /d /c ""C:\WinDev\WinDev.cmd""
    std::wstring commandLine =
        L"cmd.exe /d /c \"\"" + script + L"\"\"";

    // CreateProcessW() may modify its command-line buffer.
    // Therefore, use a mutable buffer rather than passing a const string.
    std::vector<wchar_t> mutableCommand(
        commandLine.begin(),
        commandLine.end()
    );

    // Ensure the command-line buffer is null-terminated.
    mutableCommand.push_back(L'\0');


    // STARTUPINFOW describes how the new process should be started.
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);

    // PROCESS_INFORMATION receives information about the created process.
    PROCESS_INFORMATION process{};

    std::wcout << L"\n[WinDev] Starting " << scriptName << L"...\n";


    // Create the CMD process.
    //
    // lpApplicationName:
    //   Explicit path to cmd.exe.
    //
    // lpCommandLine:
    //   Command line passed to cmd.exe.
    //
    // lpProcessAttributes / lpThreadAttributes:
    //   Default security attributes.
    //
    // bInheritHandles:
    //   FALSE, so the new process does not inherit the launcher's handles.
    //
    // dwCreationFlags:
    //   Default process creation behaviour.
    //
    // lpEnvironment:
    //   nullptr, so the child inherits the launcher's environment.
    //
    // lpCurrentDirectory:
    //   WinDev root directory. This is important because the CMD scripts
    //   may use relative paths.
    //
    // lpStartupInfo / lpProcessInformation:
    //   Process startup configuration and returned process handles.
    const BOOL created = CreateProcessW(
        cmdExe.c_str(),
        mutableCommand.data(),
        nullptr,
        nullptr,
        FALSE,
        0,
        nullptr,
        root.c_str(),
        &startup,
        &process
    );

    if (!created) {
        std::wcerr << L"[WinDev] CreateProcessW failed (error "
                   << GetLastError() << L").\n";
        return 1;
    }


    // Close the thread handle because the launcher does not need it.
    // The process handle is retained so we can wait for completion.
    CloseHandle(process.hThread);


    // Wait indefinitely until the CMD process terminates.
    //
    // This keeps the launcher active while the selected environment is
    // running. Once the CMD script exits, execution returns to the menu.
    WaitForSingleObject(
        process.hProcess,
        INFINITE
    );


    // Retrieve the exit code of the CMD process.
    DWORD exitCode = 1;

    if (!GetExitCodeProcess(process.hProcess, &exitCode)) {
        exitCode = 1;
    }

    // Release the process handle.
    CloseHandle(process.hProcess);

    return exitCode;
}


// -----------------------------------------------------------------------------
// User interface
// -----------------------------------------------------------------------------

// Displays the WinDev launcher banner and terminal selection menu.
//
// Raw string literal (LR"...") is used to preserve the ASCII artwork without
// requiring escape sequences for backslashes.


void PrintMenu() {
    // Modern 24-bit gradient banner, with a 16-colour fallback for ConEmu.
    // Set WINDEV_BANNER=classic to force the fallback in any terminal.
    constexpr const wchar_t* RESET = L"\x1b[0m";

    constexpr const wchar_t* B1 = L"\x1b[38;2;86;212;221m";
    constexpr const wchar_t* B2 = L"\x1b[38;2;100;204;235m";
    constexpr const wchar_t* B3 = L"\x1b[38;2;114;196;248m";
    constexpr const wchar_t* B4 = L"\x1b[38;2;139;187;255m";
    constexpr const wchar_t* B5 = L"\x1b[38;2;174;178;255m";
    constexpr const wchar_t* B6 = L"\x1b[38;2;210;168;255m";

    constexpr const wchar_t* TITLE = L"\x1b[1;38;2;240;246;252m";
    constexpr const wchar_t* GOLD  = L"\x1b[38;2;227;179;65m";
    constexpr const wchar_t* DIM   = L"\x1b[38;2;139;148;158m";
    constexpr const wchar_t* LINE  = L"\x1b[38;2;72;79;88m";
    constexpr const wchar_t* GREEN = L"\x1b[38;2;126;231;135m";
    constexpr const wchar_t* WHITE = L"\x1b[1;38;2;240;246;252m";

    constexpr const wchar_t* C16A = L"\x1b[96m";
    constexpr const wchar_t* C16B = L"\x1b[94m";
    constexpr const wchar_t* C16C = L"\x1b[95m";
    constexpr const wchar_t* C16W = L"\x1b[1;97m";
    constexpr const wchar_t* C16D = L"\x1b[90m";

    const wchar_t* body[6]   = { B1, B2, B3, B4, B5, B6 };

    wchar_t bannerSetting[32]{};
    const DWORD bannerLength = GetEnvironmentVariableW(
        L"WINDEV_BANNER", bannerSetting, static_cast<DWORD>(sizeof(bannerSetting) / sizeof(bannerSetting[0])));

    const bool forceClassic =
        bannerLength > 0 && _wcsicmp(bannerSetting, L"classic") == 0;

    const bool isConEmu = GetEnvironmentVariableW(
        L"ConEmuPID", nullptr, 0) > 0;

    const bool classic = forceClassic || isConEmu;

    const wchar_t* logoLines[] = {
        L"  ██     ██  ██  ███    ██  ██████  ███████ ██    ██",
        L"  ██     ██  ██  ████   ██  ██   ██ ██      ██    ██",
        L"  ██  █  ██  ██  ██ ██  ██  ██   ██ █████   ██    ██",
        L"  ██ ███ ██  ██  ██  ██ ██  ██   ██ ██       ██  ██ ",
        L"   ███ ███   ██  ██   ████  ██████  ███████   ████  "
    };

    std::wstring menu;
    menu.reserve(4096);
    menu += L"\n";

    if (classic) {
        const wchar_t* classicColors[] = { C16A, C16A, C16B, C16B, C16C };
        for (int i = 0; i < 5; ++i) {
            menu += classicColors[i];
            menu += logoLines[i];
            menu += RESET;
            menu += L"\n";
        }
        menu += L"\n";
        menu += C16D;
        menu += L"  ──────────────────────────────────────────────────";
        menu += RESET;
        menu += L"\n";
        menu += C16W;
        menu += L"       PORTABLE  ·  SCIENTIFIC  ·  DEVELOPMENT";
        menu += RESET;
        menu += L"\n";
        menu += C16D;
        menu += L"              © 2026 Harsh Kumar Narula";
        menu += RESET;
        menu += L"\n";
        menu += C16D;
        menu += L"  ──────────────────────────────────────────────────";
        menu += RESET;
        menu += L"\n\n";
    }
    else {
        // The six letters are individually colour-coded across the logo.
        // The supplied five-line block-letter artwork is retained verbatim.
        for (int row = 0; row < 5; ++row) {
            menu += L"  ";
            menu += body[row];
            menu += logoLines[row];
            menu += RESET;
            menu += L"\n";
        }
        menu += L"\n";
        menu += LINE;
        menu += L"  ──────────────────────────────────────────────────";
        menu += RESET;
        menu += L"\n";
        menu += TITLE;
        menu += L"       PORTABLE  ·  SCIENTIFIC  ·  DEVELOPMENT";
        menu += RESET;
        menu += L"\n";
        menu += DIM;
        menu += L"              © 2026 Harsh Kumar Narula";
        menu += RESET;
        menu += L"\n";
        menu += LINE;
        menu += L"  ──────────────────────────────────────────────────";
        menu += RESET;
        menu += L"\n\n";
    }

    menu += GREEN; menu += L"   1  "; menu += WHITE; menu += L"Windows Terminal"; menu += RESET; menu += L"\n";
    menu += GREEN; menu += L"   2  "; menu += WHITE; menu += L"ConEmu"; menu += RESET; menu += L"\n";
    menu += GREEN; menu += L"   3  "; menu += WHITE; menu += L"Alacritty + Zellij"; menu += RESET; menu += L"\n\n";
    menu += GOLD; menu += L"   Q  Exit"; menu += RESET; menu += L"\n\n";
    menu += LINE; menu += L"  ------------------------------------------------"; menu += RESET; menu += L"\n";

    HANDLE output = GetStdHandle(STD_OUTPUT_HANDLE);
    if (output == nullptr || output == INVALID_HANDLE_VALUE) {
        return;
    }

    std::wcout.flush();

    DWORD written = 0;
    if (!WriteConsoleW(
            output,
            menu.c_str(),
            static_cast<DWORD>(menu.size()),
            &written,
            nullptr)) {
        std::wcout << menu << std::flush;
    }
}



} // namespace


// -----------------------------------------------------------------------------
// Application entry point
// -----------------------------------------------------------------------------

// wmain() is used instead of main() because the application works with
// wide-character Windows APIs and std::wstring throughout.
//
// This avoids unnecessary conversions between Unicode and narrow strings.
// Wait up to timeoutMs for the first key. If no key is pressed, select "1".
// Once the user starts typing, collect the complete line until Enter.
bool ReadChoiceWithTimeout(std::wstring& choice, DWORD timeoutMs) {
    HANDLE input = GetStdHandle(STD_INPUT_HANDLE);
    DWORD inputMode = 0;

    // Preserve normal line-based input when stdin is redirected.
    if (input == nullptr ||
        input == INVALID_HANDLE_VALUE ||
        !GetConsoleMode(input, &inputMode)) {
        return static_cast<bool>(std::getline(std::wcin, choice));
    }

    const ULONGLONG deadline = GetTickCount64() + timeoutMs;

    // Wait for the first key, without blocking the launcher.
    while (GetTickCount64() < deadline) {
        if (_kbhit()) {
            break;
        }
        Sleep(10);
    }

    if (!_kbhit()) {
        choice = L"1";
        std::wcout << L"1 (default)\n" << std::flush;
        return true;
    }

    // The user has started entering a choice. Read until Enter.
    for (;;) {
        const wint_t key = _getwch();

        // Ignore extended-key prefixes (arrows, function keys, etc.).
        if (key == 0 || key == 0xE0) {
            (void)_getwch();
            continue;
        }

        if (key == L'\r' || key == L'\n') {
            std::wcout << L"\n" << std::flush;
            return true;
        }

        if (key == L'\b') {
            if (!choice.empty()) {
                choice.pop_back();
                std::wcout << L"\b \b" << std::flush;
            }
            continue;
        }

        if (key == 3) { // Ctrl+C
            return false;
        }

        if (key >= 32) {
            choice.push_back(static_cast<wchar_t>(key));
            std::wcout << static_cast<wchar_t>(key) << std::flush;
        }
    }
}

int wmain() {

    // Configure the console for UTF-8 input and output.
    //
    // This is useful for displaying Unicode characters in the banner and
    // other messages, provided the selected terminal/font supports them.
    SetConsoleOutputCP(CP_UTF8);
    SetConsoleCP(CP_UTF8);
	HANDLE console = GetStdHandle(STD_OUTPUT_HANDLE);
DWORD consoleMode = 0;

if (GetConsoleMode(console, &consoleMode)) {
    SetConsoleMode(
        console,
        consoleMode | ENABLE_VIRTUAL_TERMINAL_PROCESSING
    );
}


    // -------------------------------------------------------------------------
    // Determine the WinDev root directory
    // -------------------------------------------------------------------------

    std::wstring root;

    try {

        // The executable's parent directory is treated as the WinDev root.
        root = GetExeDirectory();

    } catch (const std::wstring& error) {

        // Report an error if the executable path cannot be determined.
        std::wcerr << L"[WinDev] ERROR: " << error << L"\n";

        return 1;
    }


    std::wcout << L"[WinDev] Root: " << root << L"\n";


    // -------------------------------------------------------------------------
    // Extract embedded CMD scripts
    // -------------------------------------------------------------------------

    // Extract all three CMD files into the same directory as WinDev.exe.
    //
    // If extraction fails, the launcher cannot safely continue because the
    // terminal launch scripts may be missing or incomplete.
    if (!ExtractAll(root)) {

        std::wcerr << L"\n[WinDev] Could not extract embedded CMD launchers.\n"
                   << L"Check that the directory is writable.\n";

        system("pause");

        return 1;
    }


    // -------------------------------------------------------------------------
    // Display the menu once and launch exactly one terminal environment.
    // The launcher exits after the selected CMD script returns. It does not
    // return to the menu, preventing repeated terminal launches.
    // -------------------------------------------------------------------------

    PrintMenu();

    std::wcout << L"  Select terminal (default 1 in 3s): " << std::flush;

    std::wstring choice;

    if (!ReadChoiceWithTimeout(choice, 3000)) {
        return 0;
    }

    // Exit if the user enters Q or q.
    if (choice == L"q" || choice == L"Q") {
        return 0;
    }

    // Map the menu selection to its corresponding CMD script.
    const wchar_t* script = nullptr;

    if (choice == L"1") {
        script = L"WinDev.cmd";
    }
    else if (choice == L"2") {
        script = L"WinDev-ConEmu.cmd";
    }
    else if (choice == L"3") {
        script = L"WinDev-Alacritty.cmd";
    }
    else {
        std::wcerr << L"\n[WinDev] Invalid selection. Exiting.\n";
        return 1;
    }

    // Launch the selected terminal environment once.
    const DWORD result = LaunchBatch(root, script);

    if (result != 0) {
        std::wcerr << L"\n[WinDev] Terminal launcher exited with code "
                   << result << L".\n";
    }

    // Close the base launcher process after the selected script returns.
    return static_cast<int>(result);

}