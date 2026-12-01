# OpenCast Native 0.3 build status

## Source checks performed in this workspace

- Windows receiver Python source passed `py_compile`.
- GitHub Actions workflow parsed as YAML and contains two jobs: Windows EXE and Android APK.
- Android manifest parsed as XML.
- Accessibility service and resource declarations are present in the Android project.

## Not verified here

- The Windows EXE must be built by GitHub Actions on a Windows runner; this Linux workspace did not produce a Windows binary.
- The Android APK must be compiled by the cloud workflow; Android SDK/Gradle build was not run in this workspace.
- Mouse/touch control, OBS Window Capture, and frame pacing still require real-device testing on the Samsung M17 5G and the user's Windows PC.
- General game keyboard mapping, native audio forwarding, and a 24-hour soak test are not completed.
