# ZV-1 Wi-Fi

Copy the latest JPEG from a Sony ZV-1 to a Windows PC over Wi-Fi, or pick one by filename.

## Setup

- Windows 11, Python 3.14 (x64) and PowerShell.
- Pair the camera with this PC over USB using [Sony’s PlayMemories Home instructions](https://helpguide.sony.net/dc/1910/v1/en/contents/TP0002870043.html). Skip this if **Send to Computer** already points to this PC.
- Use the same trusted network for both devices. The Windows network profile must be **Private**. Transfers are unencrypted.

Select **Code → Download ZIP**, extract the archive and open PowerShell in the folder containing `zv1.py`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
```

## Transfer

Unplug the camera’s USB cable and close any automatic Sony importer. Run one of these commands in the same folder.

**Latest JPEG** by capture time

```powershell
.\.venv\Scripts\python.exe zv1.py
```

**Specific JPEG** (replace `DSC00001.JPG` with the camera filename)

```powershell
.\.venv\Scripts\python.exe zv1.py DSC00001.JPG
```

Then select **MENU → Network → Send to Computer** on the camera within three minutes.

Photos go to `Pictures\Sony ZV-1` in your Windows user folder. If the name already exists, the receiver compares the files after downloading. It skips identical copies and stops with an error if the files differ.

Supported files are JPEGs up to 64 MiB with eight ASCII letters, digits or underscores before `.JPG` or `.JPEG`.

## Troubleshooting

If the camera stays on “Connecting”, check the Windows **SSDP Discovery** service and disconnect other Sony USB devices. To check discovery without copying a photo, select **Send to Computer** first, then run this command.

```powershell
.\.venv\Scripts\python.exe zv1.py --check
```

---

Tested on one paired ZV-1 with PlayMemories Home uninstalled. A JPEG transferred by filename matched the SD card original byte for byte.

[MIT license](LICENSE) · Code and tests generated with OpenAI Codex.
