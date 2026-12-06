# WinDev-MSYS2

WinDev-MSYS2 is the portable MSYS2 UCRT64 development environment
used by WinDev for native Windows development.

The environment can be created automatically using the
[WinDev-MSYS2 Builder](../Builders/WinDev-MSYS2/README.md).

The instructions below document the original manual setup
and customization process. For new builds, the automated
builder is the recommended approach.


1. Install msys2 here
2. Add the following content to /etc/profile

```bash

# ============================================================
# WinDev - Load MSYS2 Custom Profile
# ============================================================
#
# Load WinDev-specific shell configuration from WinDev-Base.
#
# Profile location:
#   WinDev-Base/_Toolchains/msys2-profile.sh
#
# WINDEV_BASE is expected to be initialized by the WinDev
# launcher before this section executes.
#
# The profile can reside in either:
#   1. A writable WinDev-Base directory during development.
#   2. A mounted WinDev-Base ISO during distribution.
#
# ============================================================

if [[ -n "$WINDEV_BASE" ]]; then

    # Convert the resolved Base path to MSYS2 path format.
    windev_base_path="$(cygpath -u "$WINDEV_BASE")"

    # Construct the path to the custom MSYS2 profile.
    windev_profile="$windev_base_path/_Toolchains/msys2-profile.sh"

    # Load the custom profile if it exists.
    if [[ -f "$windev_profile" ]]; then

        source "$windev_profile"

    else

        echo "[WinDev] WARNING: MSYS2 profile not found:" >&2
        echo "          $windev_profile" >&2

    fi

    # Clean up temporary variables.
    unset windev_base_path
    unset windev_profile

else

    echo "[WinDev] WARNING: WINDEV_BASE is not defined." >&2
    echo "          Custom MSYS2 profile was not loaded." >&2

fi

# ============================================================
# End of WinDev Custom Profile Loader
# ============================================================
```
3. Update with pacman -Syu (do it 2-3 times)
4. Install these packages

```bash
pacman -S axel make tree bc bison diffutils dos2unix flex m4 patch sharutils zip unrar mingw-w64-ucrt-x86_64-{vtk,itk,muparser,armadillo,cmake-gui,gcc,gcc-fortran,qt6,cli11,openvr,anari-sdk,boost,seacas,adios2,gl2ps,proj,openslide,eigen3,utf8cpp,exprtk,nlohmann-json,gtest,wxwidgets3.2,git-gui,graphviz,doxygen,ntldd,opencv,upx,octave,codeblocks,toolchain,qt-creator,indent,putty,clang,clang-tools-extra,llvm-openmp}
```
5. REMOVE LARGE and UNNECESSARY PACKAGES:
```bash
pacman -R mingw-w64-ucrt-x86_64-qt6-doc
```
6. clear pacman cache located in /var/cache/pacman/pkg/
7. This directory roughly looks like:

```
.
├── autorebase.bat
├── bin
├── clang64
├── clang64.exe
├── clang64.ico
├── clang64.ini
├── clangarm64
├── clangarm64.exe
├── clangarm64.ico
├── clangarm64.ini
├── components.xml
├── dev
├── etc
├── home
├── InstallationLog.txt
├── installer.dat
├── installerResources
├── mingw32
├── mingw32.exe
├── mingw32.ico
├── mingw32.ini
├── mingw64
├── mingw64.exe
├── mingw64.ico
├── mingw64.ini
├── msys2.exe
├── msys2.ico
├── msys2.ini
├── msys2_shell.cmd
├── network.xml
├── opt
├── proc
├── tmp
├── ucrt64
├── ucrt64.exe
├── ucrt64.ico
├── ucrt64.ini
├── usr
└── var

16 directories, 27 files
```
8.    [Patches](ITK_MSYS2_HDF5_Patches_README.md) should be applied as described in [ITK_MSYS2_HDF5_Patches_README.md](ITK_MSYS2_HDF5_Patches_README.md) file. There are 3 "sed" commands for each patch, given below - 

```bash
sed -i \
's/IMPORTED_LINK_DEPENDENT_LIBRARIES_RELEASE "hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared"/IMPORTED_LINK_DEPENDENT_LIBRARIES_RELEASE "hdf5_cpp;hdf5;hdf5_hl"/g' \
/ucrt64/lib/cmake/ITK/ITKTargets-release.cmake
```
And

```bash
sed -i \
'/INTERFACE_LINK_LIBRARIES "hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared/s/hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared/hdf5_cpp;hdf5;hdf5_hl/' \
/ucrt64/lib/cmake/ITK/ITKTargets.cmake
```

And

```bash
sed -i \
's/set(ITKHDF5_LIBRARIES "hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared")/set(ITKHDF5_LIBRARIES "hdf5_cpp;hdf5;hdf5_hl")/' \
/ucrt64/lib/cmake/ITK/Modules/ITKHDF5.cmake
```
The above patches are necessary for ITK-VTK-dependent CMake projects to work. The [ITK_MSYS2_HDF5_Patches_README](ITK_MSYS2_HDF5_Patches_README.md) was originally prepared for an older version of ITK (5.4.6-2), but the same three patches are still required for the current MSYS2 ITK package.

For builds produced by the **WinDev-MSYS2 Builder**, the three patches are applied automatically after pacman installs ITK and before the runtime is validated and staged. The patcher does not pin to a particular ITK version; instead, it checks the installed CMake metadata signatures and expected replacement counts.

For manual MSYS2 installations, apply the three `sed` commands provided in the detailed patch README and retain the `.bak` files for rollback.


9. **ITK MINC2 runtime DLL placement:** The MSYS2 UCRT64 ITK package places `libitkminc2.dll` in `/ucrt64/lib/`, while runtime DLLs should be discoverable from `/ucrt64/bin/` (the UCRT64 runtime search path). Copy it with:

```bash
cp -p /ucrt64/lib/libitkminc2.dll /ucrt64/bin/libitkminc2.dll
```

**Keep the original `/ucrt64/lib/libitkminc2.dll` and `/ucrt64/lib/libitkminc2.dll.a`.** The installed ITK CMake imported target can refer to the DLL at its original `lib` location, and the `.dll.a` file is the link-time import library. Do not move or delete either file. The WinDev-MSYS2 Builder performs and verifies the additional runtime copy automatically.
