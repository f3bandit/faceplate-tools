# Panel notes: the revised (V1.2) Pixel Matrix

Measured in December 2026 on one revised panel bought new, shipped in December 2026, over its USB serial link (CH340, 1,000,000 baud). Everything below is what that panel did. Other units may differ.

For the protocol itself (framing, CRC, commands) see [hodapp/pixel-faceplate's PROTOCOL.md](https://github.com/hodapp/pixel-faceplate/blob/main/PROTOCOL.md). These notes only cover what's different on V1.2.

## Firmware version

`01 F0 08` (factory test screen 8) shows the firmware version on the panel. This unit showed **V1.2**. `01 F0 00` returns to the normal display. Neither command answers over serial.

Earlier community testing in October 2026 was on V1.1.

## Pictures are kept in RAM

On V1.1 every GIF upload is written to the panel's SPI flash, and the stored picture comes back after a power cut. On this V1.2 panel:

1. A 149-byte GIF upload was confirmed (`01 0B` answered `01`) in **5 ms**. On V1.1 the end confirmation takes 129 ms or more even for the smallest picture, because the panel erases and programs flash sectors first.
2. After unplugging the panel's USB for 5 seconds, it came back **blank**. V1.1 replays its stored picture on power-up.
3. Sending the same GIF's begin frame again (`01 04` with the same size and CRC32) answered **`01`** ("send it"), not `02` ("already stored").

So V1.2 keeps uploaded pictures in RAM. Uploading does not wear the flash, and the panel must be sent its picture again after every power loss.

JSAUX's open-source repository says the same in its own words: on faceplates shipped before November 2026, every uploaded frame is saved to storage.

What wasn't checked: whether brightness changes or built-in animation picks still write the settings record on V1.2. Faceplate Tools only sends brightness when the value changes and never picks built-in animations.

## Command 0x0A

A sweep of every unused command number with an empty payload found one change from V1.1:

| Command | V1.1 (Oct 2026) | V1.2 (this unit) |
|---|---|---|
| `01 0A` | silent | answers `00` |
| every other unused number in 0x00–0xEF | silent | silent |

The sweep:
- covered 0x00, 0x06–0x08, 0x0A, 0x0C–0x1F and 0x23–0xEF;
- left out `0x03` (a download channel) and 0xF1–0xFF;
- checked that the panel still answered power after each command, which it did every time.

`0x0A` answered `00` (rejected), within about 5 ms, to every payload tried:
- all zeros, 1 to 64 bytes;
- a first byte of 1–8 followed by zeros, 1 to 10 bytes;
- every byte set to 01, 0x32 or 0x64, 1 to 16 bytes;
- a 7-byte payload in the clock command's date format;
- an empty payload, and payloads `00` and `01`, while a GIF upload was open.

Built-in animations (`01 21`) still accept only 00–03.

What `0x0A` does is unknown. JSAUX's software (PIXEL V1.35 for SteamOS, V1.1 for Windows, and the open-source repository) doesn't use it. Faceplate Tools uses its reply only to tell V1.2 from V1.1.

## Clock

`01 05` with the 7-byte time payload works on V1.2, as on V1.1, and answers `01`.

## Telling the versions apart without writing anything

- Send `01 0A` with no payload. An answer means V1.2 or later, silence means V1.1.
- Time the first upload's end confirmation. About 5 ms means RAM, 100 ms or more means flash.

Faceplate Tools does both on every connect.
