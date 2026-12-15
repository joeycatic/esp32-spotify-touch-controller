# Simplify 7B setup

## Phase 0 findings

The fast path starts with prebuilt ESP-IDF firmware for the Waveshare ESP32-S3-Touch-LCD-7B, SKU 31726. Flash over UART1, run one-time provisioning on the host, then start Spotify on the audio device. The touchscreen can reset setup and BOOT held at reset can enter provisioning. The serial host supplies the Wi-Fi and Spotify values in both cases. The developer build, flash, and provision commands stay available.

The project is a release candidate. The existing November 7, 2026 one-hour soak and feature checks cover one physical 7B running the existing source-built workflow. Every new flash, provision, playback, and recovery path described here is **UNVERIFIED ON HARDWARE**. The official Waveshare store entry identifies the touch model as SKU 31726. [Waveshare product page](https://www.waveshare.com/esp32-s3-lcd-7b.htm?sku=31726)

## Clean build and CI inputs

`make bootstrap` installs Arduino CLI 1.5.1, Arduino-ESP32 3.3.11, LVGL 8.4.0, Arduino GFX 1.6.7, ArduinoJson 7.4.3, TJpg_Decoder 1.1.0, and the pyserial 3.5 virtual environment. `make build-idf` needs a recursive ESP-IDF `v5.5.5` checkout, its ESP32-S3 tools and exactly one installed IDF 5.5 Python environment. The build copies the pinned Arduino `cores`, `libraries`, `variants`, `CMakeLists.txt`, and `Kconfig.projbuild` into `build/idf-components/arduino`. CMake uses the installed sketch libraries and obtains LittleFS 1.22.1 from the checked-in component manifest and lockfile. The build compiles the bootloader, SDK and sketch with `sdkconfig.defaults` and the existing 16 MB partition table.

On a 12-logical-CPU Linux workstation, a clean `make build-idf` for `0740da8` took **61.05 seconds** wall time with no SDK config, object files or managed components in the isolated checkout. The benchmark reused the pinned Arduino installation, the ESP-IDF checkout and the downloaded ESP32-S3 tools. Recreating the IDF Python 3.12.13 environment with `install.sh esp32s3` and the existing tool binaries took **14.99 seconds** separately. The original local environment pointed at a stale Python installation and failed activation because `rich` was absent. The isolated environment fixed the benchmark without touching the original one. Full toolchain downloads and hosted-runner timings were outside this measurement.

Use Ubuntu 24.04 with pinned Python 3.12, Git, curl, tar, g++, CMake, Ninja, ccache and the ESP-IDF ESP32-S3 install script. Use the same initialization in CI and the tagged build. Key the Arduino installation cache on OS, architecture, tool versions, `scripts/bootstrap.sh`, and `arduino-cli.yaml`. Exclude downloaded archives from that cache. Key the ESP-IDF checkout and tools on OS, architecture, Python version and the IDF tag, and the managed component cache on `firmware/idf/dependencies.lock`. Check actual runner disk usage before deciding which caches should share one job. Cached virtual environments must use the same Python path and version. If import or activation fails, recreate the environment from the pinned interpreter. Use `IDF_CCACHE_ENABLE=1` with a bounded compiler cache keyed on the toolchain and settings, with a restore prefix for earlier commits. Start with a clean generated SDK config and build tree on each job. Avoid caching generated binaries and local recovery or provisioning data. The hosted runner timing, including a cache miss, remains to be measured against the 30-minute timeout. [GitHub-hosted runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

## Generated flash images

The generated `build/firmware-idf/flasher_args.json` names ESP32-S3 and initially flashes the following four images. The emitted flash settings are `dio`, `80m`, and `16MB`, matching the bootloader image header inspected with esptool 5.3.1. Those are flash settings. The separately configured octal PSRAM runs at 120 MHz.

| Offset | Build output relative to `build/firmware-idf` | Measured bytes | Function |
| --- | --- | ---: | --- |
| `0x0` | `bootloader/bootloader.bin` | 22,272 | ESP-IDF bootloader |
| `0x8000` | `partition_table/partition-table.bin` | 3,072 | Project partition table |
| `0xe000` | `ota_data_initial.bin` | 8,192 | Initial OTA selection. The image contains erased bytes, so with this table the bootloader starts `app0`. |
| `0x10000` | `spotify_7b.bin` | 1,654,976 | Application in `app0`, with a 3 MiB slot. |

The NVS partition spans `0x9000` through `0xdfff`. The second application slot starts at `0x310000`, FFat at `0x610000`, and the coredump partition at `0xff0000`. Release assets should contain separate images with offsets, sizes, SHA-256 hashes, tagged version and commit. Validate image bounds after rounding up to 4 KiB flash erase sectors. A raw merged image across these offsets pads the NVS gap and can erase provisioning. Publish only separate images. [Espressif flash erase and merge behavior](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/basic-commands.html)

## Serial provisioning and storage

The host resolves the CH343 port first, with Espressif native USB as a fallback and an explicit port required for ambiguity. The board connector labeled **UART1 / USB TO UART** links the adapter to the ESP32's UART0 when the nearby DIP switch is routed to the ESP32. A USB-C data cable is required.

At 115200 baud the host sends one compact, UTF-8 JSON object terminated by LF. The host waits two seconds after opening, discards buffered input and sends chunks of up to 128 bytes with a 20 ms pause between chunks. The board ignores CR, reads by line and caps each frame at 4096 bytes. The implemented command is `v: 1`, `type: "provision"`, with `wifi.ssid`, `wifi.password`, `spotify.client_id`, and `spotify.refresh_token`. The host validates bounds before writing. The device validates the received fields and reads back the saved record. It replies with one `v: 1`, `type: "provision_result"` JSON line containing `ok`, `code` and `message`. On success, the board reports `ok: true` and restarts. On failure it returns a code such as `invalid_json`, `payload_too_large` or `storage_failed`. The current host ignores ordinary serial diagnostics while waiting for the result.

NVS namespace `spotctl` holds the SSID, Wi-Fi password, Spotify Client ID and refresh token in versioned A/B slots. The firmware writes the schema marker after the other values, switches the `active` slot and checks the written record. Spotify access tokens live in RAM. The local utility opens an OAuth loopback callback at `http://127.0.0.1:8765/callback`, checks the random state, exchanges the code with the PKCE verifier and checks the account with `GET /v1/me`. Provisioning uses no client secret.

## Browser provisioning feasibility

Spotify documents code exchange with browser `fetch`, a random per-tab state, an S256 challenge, and a public Client ID. A prospective project callback would be `https://joeycatic.github.io/esp32-spotify-touch-controller/provision/`, registered exactly in each user's app. A noncredentialed form POST with deliberately invalid inputs to `accounts.spotify.com/api/token` returned HTTP 400 and `Access-Control-Allow-Origin: https://joeycatic.github.io`. An OPTIONS probe of `api.spotify.com/v1/me` returned HTTP 200 and allowed that origin and the `Authorization` header. These probes establish present CORS behavior for the tested requests. A successful authorization code exchange and profile fetch with a real allowlisted account have yet to be verified. [Spotify browser PKCE tutorial](https://developer.spotify.com/personal/documentation/web-api/tutorials/user-authorization-with-pkce) · [Spotify redirect URI rules](https://developer.spotify.com/personal/documentation/web-api/concepts/redirect_uri)

Desktop Chrome and Edge can open a serial port from an HTTPS page with an explicit user gesture and stream the same UTF-8 bytes at 115200 baud. Browser permission and port selection differ from the current host resolver. Web Serial exposes USB vendor and product IDs, while the Python resolver also uses descriptions and does its own priority and ambiguity checks. CH343 enumeration, DTR/RTS behavior, Linux serial access, chunk pacing and physical acknowledgements remain **UNVERIFIED ON HARDWARE**. [Chrome Web Serial documentation](https://developer.chrome.com/docs/capabilities/serial)

There are two reasons to choose standalone provisioning for this release. A normal HTTPS OAuth callback sends the short-lived authorization code and state in the initial URL request to the Pages endpoint, even if page JavaScript later clears the address bar. No Wi-Fi password, refresh token or access token is required in that request, but the code is sensitive and this project already has a loopback flow. A browser implementation would also need a way to share the existing tested encoder and preserve discovery behavior within browser permission constraints. Shipping a second JavaScript encoder and resolver would duplicate logic the user asked to reuse. Both the user's Spotify developer app and Premium playback remain required. Spotify now calls the personal tier **Personal** and documents up to five allowlisted users. [Spotify app requirements](https://developer.spotify.com/personal/documentation/web-api/concepts/apps)

## Standalone provisioning recommendation

Use Option B as the primary path. Package the existing Python CLI with pinned PyInstaller and pyserial versions in console-mode, one-file bundles. Build natively on Linux x64, macOS Apple silicon and Intel, and Windows x64, then attach bundles and SHA-256 checksums to the release. GitHub lists `macos-15` for arm64 and `macos-15-intel` for x64. Start Linux builds on the oldest supported runner distribution to limit the glibc baseline. The packaged CLI keeps the localhost callback, existing tests, port detection and one protocol implementation. The user starts the executable from a terminal for help or guided prompts. [PyInstaller one-file and platform behavior](https://pyinstaller.org/en/stable/operating-mode.html) · [GitHub runner architectures](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

Smoke-test `--help`, native executable architecture and discovery through the bundled binary on each runner. Document Linux device permissions, macOS executable permissions and Gatekeeper behavior, and Windows publisher reputation prompts as applicable to unsigned release binaries. Test the callback exchange and serial responses with simulated inputs. Running a downloaded binary end to end with CH343 and Spotify is **UNVERIFIED ON HARDWARE**.

## Fresh install and update safety

The POSIX checked flasher compares the board's live partition bytes with the build and normally requires a verified recovery backup. PowerShell checks the table against the locally verified backup for the connected device. The POSIX flasher has explicit overrides for a missing backup, a layout change and writing initial OTA data. A fresh board with a different vendor partition table does not pass the default POSIX preflight. The backed-up PowerShell comparison flow also assumes a matching table and normal `app0` selection. Both developer scripts stay in place.

- **Fresh install.** Only for the exact 7B with a blank flash or vendor firmware the owner intends to replace. Explain the vendor/demo loss and link a local 16 MB backup and restore procedure before offering the installer. Write the four separate images after explicit acknowledgement. A replaced partition table can reinterpret existing vendor data. The owner needs a backup to recover those original bytes. A chip check alone identifies an ESP32-S3, so users must check the board label and UART1 connection. The real vendor-to-project transition is **UNVERIFIED ON HARDWARE**.
- **Update.** Verify the live partition-table bytes before writing and verify the existing OTA selection boots `app0`. A mismatched table, a board selecting `app1`, or a read failure should stop before any writes. Write bootloader, the matching partition table and `app0` with no full erase. Keep NVS and OTA selection. This matters even with separate images. A blind `app0` write can leave `app1` selected, and changing a partition table can make existing credentials inaccessible. Confirm the upgrade still boots and connects with existing provisioning. **UNVERIFIED ON HARDWARE**.

ESP Web Tools 10.5.2 defaults to a whole-chip erase if it cannot identify the existing firmware via Improv. This firmware uses its own protocol and provides no Improv identity. The `new_install_prompt_erase` setting offers an unchecked erase option, and the installer passes that option through when checked. A manifest that omits NVS and OTA data does not by itself make a stock browser update safe. The stock install path also lacks this project's live partition and active-slot checks. Browser deployment should serve tagged manifests and binaries from Pages together so firmware fetches are same-origin. A generated command can use Espressif's standalone esptool 5.3.1 builds on Linux, macOS or Windows and read the write arguments from the same manifest. [Pinned ESP Web Tools installer source](https://github.com/esphome/esp-web-tools/blob/5925f9e20ed1d9a2c3f40760b5cb7879854d1736/src/install-dialog.ts) · [Espressif release downloads](https://github.com/espressif/esptool/releases/tag/v5.3.1)

**Owner decision before implementation.** Recommend limiting the stock ESP Web Tools button to acknowledged fresh installations and routing updates to a checked standalone esptool path with the preflight above. If updates must run in the browser, use a reviewed browser adaptation with full-chip erase disabled and the same preflight on the same connection that writes. Both paths need the owner to test on the board before treating them as validated. Keep the ten-second all-power disconnect before reconnecting UART1 after flashing.

## Recommended phase order

1. Build the real 7B target in CI alongside the existing Arduino compile. Use the same build for `v*` tags, test the manifest against generated offsets and the actual images, and publish separate checksummed files. Use the matching changelog section for release notes and mark `-rc` tags as prereleases. Verify a test prerelease on a fork before publishing from the upstream repository.
2. Generate the Pages manifest and command fallback from the release assets. Test the exact write sets and the update preflight's refusal paths. Gate the fresh install button behind a hardware/backup notice. Keep the flash procedure marked **UNVERIFIED ON HARDWARE**.
3. Package and test the existing provisioner and attach checksums. Document the exact loopback URI, the Spotify account requirements and common USB/permission fixes.
4. Lead with the fast path in README, retain the contributor setup, and leave the demo slot blank for owner footage. Include the confirmed Waveshare SKU link.
5. Add a read-only setup diagnosis for POSIX and PowerShell and improve provisioning failure guidance.

## Owner verification and publication

1. Back up a vendor or blank 7B where applicable. Flash a fresh release through Chrome or Edge, remove all power for ten seconds, reconnect UART1 and check the setup screen.
2. Provision with the downloaded executable and confirm the board accepts the record and restarts. Start Spotify on a separate device and confirm the controller shows the current track and can pause/resume it.
3. Update the provisioned board, power-cycle it and verify Wi-Fi and Spotify work without re-entering credentials. Check that the update path refuses a mismatched table before writing.
4. Reset with BOOT held and verify the executable can reprovision. Confirm the saved backup is usable for recovery as appropriate.

All four steps are **UNVERIFIED ON HARDWARE**. The future publication steps are enabling GitHub Pages with the chosen workflow, pushing the first upstream release tag once checks pass, and recording the demo. The product URL returned SKU 31726 and the touch model during Phase 0. Review the store link before publishing the quick start.

## Phase 0 checks

- `make test` passed all native assertions and 28 Python tests.
- `make build` passed the existing Arduino CLI compile.
- `make build-idf` passed in the clean benchmark checkout with the expected PSRAM and cache configuration. The generated manifest contained exactly the four images above. The app occupied about 53% of its slot.
- The Spotify CORS probes used public endpoints and dummy data. No board, real Spotify credentials or flash operations were involved in Phase 0.
