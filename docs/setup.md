# Setup Guide

For prebuilt firmware and the standalone provisioner, start with the [no-toolchain quick start](../README.md#quick-start-no-toolchain). This guide also covers building from source, backing up or recovering the board, and common setup failures.

## 1. Install the Local Toolchain

Run `make doctor` to see which dependencies are present and how to fix missing prerequisites. Use `make doctor PORT=/dev/ttyACM0` to check a specific UART1 port on Linux. On Windows, run `./scripts/doctor.ps1` from PowerShell. These checks do not install dependencies, open the serial port, or write device data.

From the repository root:

```bash
make bootstrap
```

This installs Arduino CLI 1.5.1, Arduino-ESP32 3.3.11, LVGL 8.4.0, Arduino_GFX 1.6.7, ArduinoJson 7.4.3, TJpg_Decoder 1.1.0, and pyserial 3.5 under ignored project directories.

Arduino_GFX 1.6.7 is intentional. The 1.5.0 version in the original design predates an ESP32 SPI API change and does not compile with Arduino-ESP32 3.3.11.

Run the automated checks before connecting an account:

```bash
make test
```

### ESP32-S3-Touch-LCD-7B: use the source-built target

The 7B's RGB panel streams its framebuffer from PSRAM while Wi-Fi, TLS, and
artwork decoding are active. Use the source-built ESP-IDF target for the board;
it rebuilds the framework with the memory profile used by the display. Install
ESP-IDF v5.5.5 and its ESP32-S3 tools as described in the
[ESP-IDF build guide](../firmware/idf/README.md), then build:

```bash
make build-idf
```

On Windows, use the matching PowerShell scripts:

```powershell
./scripts/build-idf.ps1
./scripts/flash-idf.ps1 -Port COM4
```

Full setup and prerequisites are in [firmware/idf/README.md](../firmware/idf/README.md).

`make build` remains available as a faster Arduino CLI compile. Use
`make build-idf` for firmware intended to run on the 7B.

## 2. Flash the Board

Connect the board with a USB-C data cable:

Use the connector labeled **UART1 / USB TO UART**. Set the nearby DIP switch to route the CH343 adapter to the ESP32, not the external UART header.

The connector labeled USB is multiplexed with CAN through the board I/O expander and normally does not enumerate before firmware configures it. UART1 has the automatic download circuit and is the reliable flashing connector.

Use the checked source-built flasher:

```bash
make flash-idf
```

Before flashing, read the [ESP-IDF build guide](../firmware/idf/README.md) and
keep a verified recovery backup. On POSIX, the script requires that backup by
default; its explicit override is intended only when there is no device state
to preserve. The Windows script requires the repository's matching verified
backup.

If more than one serial device is connected, specify it:

```bash
PORT=/dev/cu.usbserial-DEVICE make flash-idf
```

On Windows, use `./scripts/flash-idf.ps1 -Port COM4`. The scripts preserve NVS
provisioning data and verify the images they write. After flashing, disconnect
all power for ten seconds before reconnecting UART1.

The host resolver ignores Bluetooth and debug pseudo-ports, recognizes both the CH343 adapter and the board's native USB, and prefers UART1 when both ports exist. It refuses to guess if multiple matching devices remain.

At boot, firmware brings up the I²C bus on GPIO8/9, the `0x24` expander and the GT911 directly; there is no board detection. An unconfigured controller displays “Connect UART1 to set up”, and a display that fails to initialize remains available for headless provisioning through UART1.

### Back up and restore the board

Before replacing the Waveshare demo, make a local 16 MB backup from the same 7B over UART1. Use the [standalone esptool 5.3.1 download](https://github.com/espressif/esptool/releases/tag/v5.3.1) or the pinned esptool installed by `make bootstrap`. Replace `PORT` with the UART1 port and invoke the binary by its path if it is outside your `PATH`.

```text
esptool --chip esp32s3 --port PORT --after no-reset-stub read-flash 0x0 0x1000000 7b-recovery.bin
esptool --chip esp32s3 --port PORT --before no-reset read-flash 0x0 0x1000000 7b-recovery-check.bin
```

Verify both files are 16,777,216 bytes and have identical SHA-256 hashes. Use `sha256sum` on Linux, `shasum -a 256` on macOS, or `Get-FileHash -Algorithm SHA256` in PowerShell. Keep one verified copy and its hash private. Flash images taken from a provisioned board can contain Wi-Fi and Spotify credentials. For the source-built flasher's separate backup directory and manifest requirements, see the [ESP-IDF hardware comparison guide](../firmware/idf/README.md#hardware-comparison).

To recover the original flash contents, verify the saved hash again and write the full backup only to the 7B it came from. Restoring replaces the whole current flash, including any provisioning performed since the backup.

```text
esptool --chip esp32s3 --port PORT write-flash --flash-mode keep --flash-size keep --flash-freq keep 0x0 7b-recovery.bin
```

Disconnect all power for ten seconds after esptool verifies the write, then reconnect UART1. The prebuilt fresh-install and checked-update paths are **UNVERIFIED ON HARDWARE**.

## 3. Create the Spotify Application

1. Sign in to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard).
2. Create an application for personal use and enable Web API access.
3. Add this redirect URI exactly:

   ```text
   http://127.0.0.1:8765/callback
   ```

4. Save the settings.
5. Add the Spotify account you will use to the app's allowlist in **User Management**. Development Mode (Personal) allows up to five users, and the app owner needs an active Premium subscription. [Spotify app requirements](https://developer.spotify.com/personal/documentation/web-api/concepts/apps)
6. Copy the application Client ID. A client secret is neither needed nor accepted by this project.

## 4. Provision over Serial

Leave the board connected and run:

```bash
make provision
```

The utility will:

1. Ask for the Client ID, 2.4 GHz Wi-Fi SSID, and Wi-Fi password.
2. Open Spotify authorization in the default browser.
3. Receive the local callback and verify its random OAuth state.
4. Exchange the authorization code using PKCE.
5. Verify the account with Spotify.
6. Detect the supported ESP32/CH343 serial port.
7. Send the validated provisioning record and wait for acknowledgement.

If port detection is ambiguous:

```bash
PORT=/dev/cu.usbserial-DEVICE make provision
# or
./scripts/provision.sh --port /dev/cu.usbserial-DEVICE
```

Credentials are entered locally. They are never generated as files and the ESP32 never echoes them.

### Provision using a release executable

Everything needed for provisioning is in the executable. Download the file for your computer from the same [GitHub release](https://github.com/joeycatic/esp32-spotify-touch-controller/releases) as the firmware. Compare its SHA-256 with that release's `SHA256SUMS`.

| System | File |
| --- | --- |
| Linux x64 | `spotctl-provision-linux-x64` |
| macOS Apple silicon | `spotctl-provision-macos-arm64` |
| macOS Intel | `spotctl-provision-macos-x64` |
| Windows x64 | `spotctl-provision-windows-x64.exe` |

On Linux or macOS, open a terminal in the download folder, make the file executable, and run it. Replace the filename for your system.

```bash
chmod +x spotctl-provision-linux-x64
./spotctl-provision-linux-x64
```

On Windows, run `.\spotctl-provision-windows-x64.exe` from PowerShell in the download folder. On macOS or Windows, an unsigned executable may need local approval. Verify the checksum before approving the downloaded file.

Use `--help` for the setup steps, `--check-port` to check the selected UART1 port before starting, or `--port COM4` (using your port name) to override detection. The prompts and browser use the same local authorization flow and `http://127.0.0.1:8765/callback` redirect URI as `make provision`. Standalone provisioning through UART1 is **UNVERIFIED ON HARDWARE**.

## 5. First Playback

Open Spotify on a phone, computer, television, or Spotify Connect speaker and start a song. The ESP32 should show playback within the active two-second polling interval. Tap the device name at the top of Now Playing to choose a different output.

Controls:

- Swipe up: open playlists and Liked Songs.
- Swipe left/right on Now Playing: next/previous track.
- Tap a playlist: browse songs when Spotify permits it.
- Tap a play-only playlist: start the whole playlist.
- Tap a song: start at that song.
- Tap the device name: output-device picker.
- Tap the volume icon: volume slider.
- Drag the progress bar and release: seek.
- Use the checkmark beside the track title to save it to or remove it from your Spotify library. This control is available for tracks and episodes, not local files.
- Tap SPOTIFY: show a QR link for the current item.
- Swipe down or use the back arrow: return.

On the 7B, the bottom navigation provides Now Playing, Library, Devices, Volume, and QR directly. The gear in the top bar opens diagnostics, touch testing, and setup reset.

## Reprovisioning and Recovery

- To change Wi-Fi or renew authorization, reset while holding BOOT, then run the standalone provisioner or `make provision`. BOOT is sampled only at startup because GPIO0 becomes an RGB display signal.
- To grant the library-save permission to an existing installation, reset while holding BOOT, then provision again. The authorization includes `user-library-modify`. Enter the Client ID and Wi-Fi details when prompted.
- Factory reset: open the gear screen and hold **Reset setup** for three seconds. Releasing early cancels it.
- Revoke access remotely: remove the application under the Spotify account’s connected-app settings. The controller will request USB authorization again after refresh fails.

## Troubleshooting

### No serial device

First confirm the cable is in **UART1 / USB TO UART**, the DIP switch targets the ESP32, and the cable supports data. Inspect USB-backed ports with:

```bash
PYTHONPATH=tools/provision .venv/bin/python -m spotify_provision.ports
```

To recover the 7B through its regular USB connector, hold BOOT while reconnecting USB and keep it held until a download begins. Prefer UART1 for normal use.

On Linux, add the current account to the serial-access group if the device is owned by `root:dialout`, then log out and back in:

```bash
sudo usermod -aG dialout "$(id -un)"
```

Group membership only reaches a session at login, so a shell opened before that
command still fails with `Permission denied: /dev/ttyACM0` even though `getent
group dialout` lists the account. Log out and back in, or run a single command
with the group applied:

```bash
sg dialout -c 'make provision'
```

Avoid running provisioning as root because it opens a browser and handles account credentials.

### Spotify callback rejected

Verify the dashboard redirect URI is exactly `http://127.0.0.1:8765/callback`; `localhost`, another port, and a trailing slash are different redirect URIs.

### No active device

Start Spotify on another device first, then open the controller’s device picker. The ESP32 is not itself an audio destination.

### Playlist says play only

This is an expected Spotify development-mode restriction for some followed non-owned playlists. Owned and collaborative playlists expose their song lists.

### Playlist or Liked Songs does not load

Use `v1.0.0-rc.2` or newer. Earlier builds could leave too little contiguous internal memory for a Spotify TLS handshake after loading row artwork. The current build prefetches and caches the playlist page, gives API traffic priority, and bounds thumbnail work. Run `make monitor` to see a TLS error code and heap diagnostics if a request still fails.

### Artwork is missing

Playback controls remain usable when an image URL is absent, decoding fails, or PSRAM is unavailable. A failed image download is retried on later playback polls; changing tracks also triggers a fresh load.

Artwork is shown on Now Playing. Playlist and song rows load only visible 64-pixel covers through a bounded cache, one idle download per pass, to preserve contiguous memory for Spotify API connections.
