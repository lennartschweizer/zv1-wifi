# ZV-1 Wi-Fi

Copy one original JPEG from a **Sony ZV-1** to a Windows PC over your home network. Run the receiver when you want a photo. It exits after one transfer and leaves the card unchanged.

I wanted to get the last shot onto my PC without plugging in a cable or importing the rest of the card. I chose the single-photo workflow and tested it with my camera. OpenAI Codex wrote the receiver and its automated tests.

## Before you start

- Use 64-bit Windows 11 with standard x64 Python 3.14 and Windows PowerShell. This is an independent, experimental tool for the original ZV-1.
- The camera must already know this PC as its **Send to Computer** destination. The receiver cannot pair them. For the initial USB setup, see [Sony’s guide](https://helpguide.sony.net/dc/1910/v1/en/contents/TP0002870043.html). The original test used PlayMemories Home for pairing.
- Put both devices on the same trusted private network. The transfer uses unencrypted PTP/IP. The camera receives the computer name and an identifier derived from the network adapter. Device discovery checks the advertised manufacturer and model, which do not prove identity.

## Install once

Download the repository using **Code → Download ZIP**, extract it and open PowerShell in the folder containing `zv1.py`. Run these commands in order.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
```

## Copy a photo

Disconnect the USB cable and close any automatic Sony importer. In the same folder, run

```powershell
.\.venv\Scripts\python.exe zv1.py
```

On the camera, select **MENU → Network → Send to Computer**. Leave it on until the terminal reports the result. The receiver waits about three minutes for discovery.

It reads the card catalogue and downloads only the JPEG with the latest camera timestamp. For shots taken in the same second, the higher filename wins. To choose a file by name instead, run the following command with your camera filename and start sending again.

```powershell
.\.venv\Scripts\python.exe zv1.py DSC00001.JPG
```

The photo goes into `Pictures\Sony ZV-1` under your Windows user folder. The receiver compares the size and SHA-256 of any file with the same name. It skips duplicates and stops on a conflict. It accepts eight-character camera filenames and JPEGs up to 64 MiB. RAW files and video are skipped.

## If the camera keeps connecting

Dismiss any previous error on the camera. Restart the receiver, then select **Send to Computer** again. Check that the selected PC is correct and that the Windows **SSDP Discovery** service is running. A different PC or adapter may require pairing again. For a discovery check without copying anything, use

```powershell
.\.venv\Scripts\python.exe zv1.py --check
```

## What was tested

The original receiver retrieved a JPEG from one ZV-1 after PlayMemories Home was uninstalled. Its SHA-256 matched the SD card original. Searching and receiving took about 70 seconds on that setup. Card size and connection speed can affect the wait.

The public version adds first-run folder creation and checks the network route. Windows tests simulate the camera and cover single-file selection, interrupted transfers and duplicate handling. They do not establish compatibility with other cameras or networks.

[MIT license](LICENSE)
