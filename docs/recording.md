# Record a window or display

Crimson records on macOS, Linux and Windows. The steps below are for the Mac; [Linux and Windows](#linux-and-windows) says what differs.

1. Open **Record Screen** in Crimson on your Mac. Choose a maximum size and frame rate. Turn on **Mac audio** or **Microphone** if you need sound.
2. Click **Choose Window or Display…** and select the source in the macOS picker. A window keeps other apps out of the picture. A display can include notifications and anything that moves across it.
3. After the countdown, the menu bar timer shows elapsed time. Click it and choose **Stop and Add to Timeline** to keep the take. To throw it away, choose **Discard Recording → Discard This Take**.

The project keeps the recording as a local SDR MP4. The size choices cap the frame at 1920 × 1080, 2560 × 1440 or 3840 × 2160, with the dimensions reversed for portrait. Crimson keeps the source proportions and uses Retina pixels when available. A small window stays at its own resolution. The frame rate is a ceiling, so a still desktop may produce fewer frames.

**Show cursor** and **Highlight clicks** are independent. macOS draws them into the video. For an editable pointer, switch both off and add one in Motion. The **Include menu bar** option applies to full displays.

## Linux and Windows

Click **Record**, set the options, and choose what to record. Crimson counts down, closes the sheet, and shows the elapsed time at the top of its window. **Stop** there, or on the Record button, adds the take to the timeline. The trash can throws it away after it has asked. When a window that is being recorded closes, the take ends and is kept. Quitting Crimson keeps it too.

| | Linux with Wayland | Linux with X11 | Windows |
| --- | --- | --- | --- |
| Choose from | the dialog of your desktop | Crimson's list | Crimson's list |
| Highlight clicks | no: Wayland tells no app about them | yes | yes |
| Computer sound | includes what Crimson plays | includes what Crimson plays | without Crimson, from Windows 10 2004 on |
| A window that others cover | recorded whole | recorded whole | recorded whole with ffmpeg 8.1 or newer and a graphics driver, else Crimson says to keep it in front |

- Under Wayland it needs PipeWire and the xdg-desktop-portal of your desktop, such as `xdg-desktop-portal-hyprland`, `-wlr`, `-gnome` or `-kde`. Which of them share single windows is up to them. If one is missing, the sheet says so.
- On Sway and similar desktops a recording of a completely still screen can wait for its first picture. It begins as soon as something on the screen changes. After 30 seconds without a picture Crimson gives up and says so.
- The film has the chosen frame rate throughout. A still desktop repeats its picture.
- A window keeps the size it has at the start. If it grows or shrinks, it is fitted into that size. Under Wayland it is cut off or gets a black edge.
- There is no **Include menu bar**, and no icon beside the clock: return to Crimson to stop.
- A recording that breaks off leaves a file ending in `.part.mp4` in the project's `assets` folder. It plays up to where it broke off, without sound.

## Privacy and recovery

- Sound starts off on each take. Mac audio may include sound from other windows. Crimson excludes its own playback. The microphone uses the default input in System Settings.
- If macOS denies access, check **System Settings → Privacy & Security → Screen & System Audio Recording** or **Microphone**. Crimson uses Apple's picker for each new take.
- Cancelling the picker or countdown creates no recording. A recording interrupted by a disk or service error can leave an unfinished movie in the project. Crimson reports its path if any data remains. Recovery depends on whether the file was finalized.

## Development checks

Run `./tests/test_capture.sh` on macOS for simulated capture and file events. Add `--layout` to check the settings controls in an undisplayed panel. Neither test opens the system picker or records media.

`python3 tests/test_capture.py` records a real screen with `native/port/capture.c`: one of its own under Linux (Xvfb), the one you look at under Windows. It checks size, rate, length, colors, the ring around a click, sound, covered and closed windows, and takes that are thrown away. The way through the portal needs a desktop, so try it by hand.

For a live check with a willing tester, select a test window with a moving timer. Verify that a click ring appears, the menu bar timer advances, and the saved clip plays on the timeline. Repeat with audio enabled and stop from Control Center. Cancel a separate take and verify that it leaves no asset.
