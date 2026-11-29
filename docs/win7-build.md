# Win7 Build Guide

This project must be packaged with `Python 3.8.x` and `PyInstaller 5.13.2` if the target machine is `Windows 7`.

Do not use `Python 3.9+`.
Do not use `PyInstaller 6.x`.
Do not assume an EXE built on the current system Python is Win7-compatible.

## Fixed build rule

The Win7 build command in this repository is:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_onefile_win7.ps1 -Python "<PATH_TO_PYTHON38>\python.exe"
```

If the EXE should also replace the desktop app copy, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_onefile_win7.ps1 -Python "<PATH_TO_PYTHON38>\python.exe" -PublishToApp
```

## Required environment

1. Windows host can be Win10 or Win11, but the build interpreter must be `Python 3.8.x 64-bit`.
2. The selected Python 3.8 must be able to run `pip`.
3. Build dependencies must come from [requirements-win7-build.txt](../requirements-win7-build.txt).
4. The Win7 machine should have the VC++ runtime installed before running the EXE.

Recommended Python version:

```text
Python 3.8.10 x64
```

## One-time setup

1. Install Python 3.8.10 x64.
2. Point `PYTHON38` to that interpreter, or pass it with `-Python`.
3. If network access needs a proxy, set it before running the script:

```powershell
$env:HTTP_PROXY = "http://127.0.0.1:7897"
$env:HTTPS_PROXY = "http://127.0.0.1:7897"
```

4. Run the Win7 build script once. It will install the pinned build dependencies automatically.

## Naming rule

This build now auto-increments the EXE name on every successful package run.

The version state is stored in [build_name_state.json](../build_name_state.json).

Example:

1. If `current_version` is `1.0`, the next package build generates `AI图片工作台1.1.exe`.
2. After that build succeeds, the state file is updated to `1.1`.
3. The next package build generates `AI图片工作台1.2.exe`.

If you need to change the naming baseline manually, edit `build_name_state.json` before packaging.

## Output

Default output:

```text
release\win7\AI图片工作台<next-version>.exe
```

If `-PublishToApp` is used, the script will also:

1. Back up the old app EXE into `backups\`.
2. Remove older app EXEs with the same naming family.
3. Copy the new Win7 EXE to `app\AI图片工作台<next-version>.exe`.

## Verification checklist

1. The script must print `Built Win7 onefile EXE`.
2. [dist_clean/AI_Image_Pipeline.spec](../dist_clean/AI_Image_Pipeline.spec) must be the spec used for the build.
3. The next generated EXE in [release/win7](../release/win7) must exist after the build.
4. Final verification should be done on a real Win7 machine.

## Current known blocker on this machine

The repository still contains a broken `venv38`, but its base Python 3.8 installation is missing. That environment cannot be reused until a real Python 3.8 interpreter is restored.
