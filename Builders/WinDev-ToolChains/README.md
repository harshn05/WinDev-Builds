# WinDev-ToolChains

## Build modes

- Default (`Build.cmd build`): MinGW-w64 and portable MSVC + Windows SDK. LLVM/Clang is not discovered, downloaded, extracted, or validated.
- Full (`Build.cmd build --full`): MinGW-w64, portable MSVC + Windows SDK, and LLVM/Clang.

Both modes preserve upstream release discovery, SHA-256 verification, download caching, MSVC license prompt, staging, and publication.

## Planning and validation

```cmd
Build.cmd plan
Build.cmd plan --full
Build.cmd validate
Build.cmd validate --full
```

Validation defaults to the minimal toolchain set. Use `--full` to validate a full build. MSVC license acceptance remains interactive by default.
