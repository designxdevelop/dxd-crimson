# Record a window or display

1. Open **Record Screen** in Crimson on your Mac. Choose a maximum size and frame rate. Turn on **Mac audio** or **Microphone** if you need sound.
2. Click **Choose Window or Display…** and select the source in the macOS picker. A window keeps other apps out of the picture. A display can include notifications and anything that moves across it.
3. After the countdown, the menu bar timer shows elapsed time. Click it and choose **Stop and Add to Timeline** to keep the take. To throw it away, choose **Discard Recording → Discard This Take**.

The project keeps the recording as a local SDR MP4. The size choices cap the frame at 1920 × 1080, 2560 × 1440 or 3840 × 2160, with the dimensions reversed for portrait. Crimson keeps the source proportions and uses Retina pixels when available. A small window stays at its own resolution. The frame rate is a ceiling, so a still desktop may produce fewer frames.

**Show cursor** and **Highlight clicks** are independent. macOS draws them into the video. For an editable pointer, switch both off and add one in Motion. The **Include menu bar** option applies to full displays.

## Privacy and recovery

- Sound starts off on each take. Mac audio may include sound from other windows. Crimson excludes its own playback. The microphone uses the default input in System Settings.
- If macOS denies access, check **System Settings → Privacy & Security → Screen & System Audio Recording** or **Microphone**. Crimson uses Apple's picker for each new take.
- Cancelling the picker or countdown creates no recording. A recording interrupted by a disk or service error can leave an unfinished movie in the project. Crimson reports its path if any data remains. Recovery depends on whether the file was finalized.

## Development checks

Run `./tests/test_capture.sh` on macOS for simulated capture and file events. Add `--layout` to check the settings controls in an undisplayed panel. Neither test opens the system picker or records media.

For a live check with a willing tester, select a test window with a moving timer. Verify that a click ring appears, the menu bar timer advances, and the saved clip plays on the timeline. Repeat with audio enabled and stop from Control Center. Cancel a separate take and verify that it leaves no asset.
