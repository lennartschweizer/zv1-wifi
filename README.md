# ZV-1 Wi-Fi

Copy one original JPEG from a Sony ZV-1 to a Windows PC over Wi-Fi. Choose the most recent JPEG by capture time or specify a filename. Files on the SD card stay untouched.

## Before you start

The camera must already be paired with this PC for **Send to Computer**. The receiver can't set up pairing. To register the PC, connect the camera via USB and follow [Sony’s instructions](https://helpguide.sony.net/dc/1910/v1/en/contents/TP0002870043.html) for PlayMemories Home.

Connect both devices to the same trusted home network. Windows must classify it as **Private**. The connection is unencrypted. The receiver checks the advertised camera model but cannot verify the device’s identity. It sends the PC name and a network adapter identifier to the device.

## Install on Windows 11

Use the standard 64-bit (x64) version of Python 3.14. Select **Code → Download ZIP** on GitHub, extract the archive and open PowerShell in the folder containing `zv1.py`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
```

## Copy a photo

Disconnect the camera’s USB cable and close any automatic Sony importer. In the folder containing `zv1.py`, run this command to get the latest JPEG.

```powershell
.\.venv\Scripts\python.exe zv1.py
```

On the camera, select **MENU → Network → Send to Computer** within three minutes. Keep the camera on until the transfer finishes. The receiver saves the photo in `Pictures\Sony ZV-1` under your Windows user folder.

If several JPEGs share the latest timestamp, the receiver picks the filename that sorts last. To request a specific JPEG, replace the example filename below and run this command instead. Then select **Send to Computer** on the camera.

```powershell
.\.venv\Scripts\python.exe zv1.py DSC00001.JPG
```

- The receiver downloads the JPEG before checking for a local copy. If the filename already exists, it reports whether the files match and leaves the existing file untouched.
- JPEGs can be up to 64 MiB. The filename must have eight characters before `.JPG` or `.JPEG`. Allowed characters are ASCII letters, digits and underscores. RAW files and videos are skipped.

## If the camera is stuck on “Connecting”

Dismiss any camera error, restart the receiver and select **Send to Computer** again. Check that the camera shows the right PC and that the Windows **SSDP Discovery** service is running. Other Sony USB devices can also block discovery.

For a single discovery check without downloading a photo, select **Send to Computer** on the camera first. While it’s connecting, run the following command.

```powershell
.\.venv\Scripts\python.exe zv1.py --check
```

## What’s been tested

The ZV-1 was paired with a PC using PlayMemories Home. After that software was removed, an earlier version of the receiver copied one JPEG over Wi-Fi. The file matched the SD card original byte for byte. Finding and transferring it took about 70 seconds.

The published version adds automatic folder creation and a network check. It passed simulated transfer tests on Windows and has not been tested with a physical camera.

[MIT license](LICENSE) · Code and tests generated with OpenAI Codex.
