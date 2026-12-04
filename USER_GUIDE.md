# Dad Image Tool User Guide

Dad Image Tool converts client photos to JPEG after they are placed in the **Drop Client Pictures Here** folder. It can also extract photos from folders, ZIP files, DOCX files, PDFs, EML email files, and Outlook MSG files.

## Install Dad Image Tool

Download the current installer here:

[**Download Dad Image Tool for Windows**](https://github.com/Necropolite/dad-image-tool/releases/latest/download/Dad-Image-Tool-Setup.exe)

The downloaded file is named `Dad-Image-Tool-Setup.exe`.

### Browser warning

Microsoft Edge may say that the installer "isn't commonly downloaded." If Edge pauses the download, open the Downloads panel, use the menu beside `Dad-Image-Tool-Setup.exe`, and choose **Keep**.

### Windows SmartScreen

If Windows shows **Windows protected your PC**:

1. Click **More info**.
2. Confirm the filename is `Dad-Image-Tool-Setup.exe`.
3. Click **Run anyway**.

### Setup

Run the installer and click **Install**. When setup finishes, leave **Open Dad Image Tool now** checked and click **Finish**.

Setup creates two desktop shortcuts:

- **Dad Image Tool** opens the application.
- **Drop Client Pictures Here** opens the watched input folder.

Dad Image Tool also starts automatically when you sign in to Windows.

## Daily workflow

1. Save or download the client's files normally.
2. Drag the original picture, folder, ZIP, DOCX, PDF, EML, or MSG file into **Drop Client Pictures Here**.
3. Wait for processing to finish.
4. The Finished batch opens automatically.
5. Move the resulting JPEGs into whatever folder you use for that horse or trim.

There is no Start button and there are no conversion settings to choose.

Do not manually unpack ZIP files or copy pictures out of DOCX, PDF, EML, or MSG files first. Drop the original item and let Dad Image Tool handle it.

## Supported inputs

### Image files

- JPG and JPEG
- PNG
- HEIC and HEIF
- WebP
- TIFF
- BMP

All supported images are written as JPEG files. Phone-photo orientation is corrected when the source contains orientation information.

### Folders and ZIP files

Folders are searched recursively. ZIP files are extracted internally and may contain folders, additional ZIP files, DOCX files, PDFs, EML files, MSG files, and supported images.

The original folder/ZIP organization is preserved in the Finished batch where practical. ZIP files using Deflate64 compression are supported.

### DOCX files

DOCX files are treated as containers for embedded pictures. Dad Image Tool extracts supported pictures in document order, converts them to JPEG, and groups them under a folder named after the document.

This includes DOCX files exported from Google Docs.

### PDF files

PDF files are treated as photo containers. Dad Image Tool extracts embedded raster pictures at their embedded resolution when possible and groups them under a folder named after the PDF.

It does not normally turn entire PDF pages into screenshots. If several photos have already been flattened into one page image, only that combined image may be recoverable.

### EML email files

EML files are treated as email photo containers. Dad Image Tool extracts supported pictures stored as MIME image parts whether they are marked as normal attachments or displayed inline in the email body.

In Gmail, an email can be saved as an EML with **More → Download message**. Drop that downloaded `.eml` file into **Drop Client Pictures Here**. The email itself is not sent anywhere and Dad Image Tool does not connect to the email account.

### Outlook MSG files

Classic Outlook commonly saves messages as `.msg` files. Dad Image Tool treats MSG files as email photo containers and extracts supported image attachments, including pictures displayed inline in the message body when Outlook stores them as attachment data.

Save the message locally, then place the `.msg` file in **Drop Client Pictures Here**. Outlook does not need to remain open while Dad Image Tool processes the saved message.

### Radiographs shared through Asteris Keystone

A **View Images** button is a link, not an attachment. Save the Asteris email as an Outlook MSG or EML file.

1. In Dad Image Tool, click **Open Asteris Email** and choose the saved message.
2. Confirm that you want to open the study. If Asteris asks you to sign in or agree to anything, do that yourself in the study window.
3. Choose the Asteris **JPEG** download or a ZIP containing JPEGs, then click **Import downloads**. Check **Finished** for the expected number of pictures.

If the built-in viewer is unavailable, open **View Images** in the original email instead and drop the downloaded JPEGs or ZIP into **Drop Client Pictures Here**.

If you only get DICOM files, such as .dcm files or a ZIP that contains them, keep those originals unchanged and use the Asteris viewer. Dad Image Tool does not read DICOM. JPEGs are convenience copies, not replacements for the original study. If JPEG export is unavailable, ask the sender for JPEG copies.

### Unsupported items

Videos, older `.doc` files, and other unsupported formats are moved to **Needs Attention** rather than deleted.

## File locations

Dad Image Tool stores its working files under your Windows Pictures folder:

```text
Pictures\Dad Image Tool\
├── Drop Client Pictures Here\
├── Finished\
├── Originals Archive\
├── Needs Attention\
└── job-history.jsonl
```

**Finished** contains dated conversion batches. Items dropped together are kept in the same batch.

**Originals Archive** contains unchanged source items after a fully successful conversion.

**Needs Attention** contains source items that could not be completed safely or did not contain usable supported pictures.

## Main window

The application window stays intentionally simple. It shows the current status and provides buttons to:

- open the drop folder;
- open Finished;
- view job history;
- check for updates.

Only one copy of Dad Image Tool runs at a time.

## Updates

Dad Image Tool checks GitHub for a newer released version after startup. You can also click **Check for Updates**.

When an update is available, approve it and wait. Dad Image Tool downloads the verified setup program, closes, installs the new version, and opens again.

The installer checksum is verified before setup is started. Updates clean obsolete application-runtime files when necessary but do not remove anything under `Pictures\Dad Image Tool`.

## Troubleshooting

### An item went to Needs Attention

The source may be damaged, password protected, incomplete, unsupported, or may not contain a usable supported picture. The original is retained so it can be inspected or tried again later.

### A DOCX, PDF, EML, or MSG did not produce the expected pictures

Keep the original. Some documents and emails store pictures in unusual ways. The source file is the best material for diagnosing or improving support later.

### No Finished folder opened

Check **Needs Attention** and confirm the original download or file copy had finished before Dad Image Tool began processing it.

### Dad Image Tool will not open

Run `Dad-Image-Tool-Setup.exe` again over the existing installation. A repair installation replaces the application files and shortcuts without deleting the Pictures data folders or job history.

### A desktop shortcut is missing

Run the installer again. Setup recreates the shortcuts without removing client data.

## Uninstall

Open **Windows Settings → Apps**, find **Dad Image Tool**, and choose **Uninstall**.

Uninstalling removes the application and shortcuts. It does not delete `Pictures\Dad Image Tool` or the files stored there.


### Drop a linked Keystone email

Drop a saved \`.eml\` or \`.msg\` containing one supported Asteris Keystone study into the
normal drop folder. No setup, checkbox, or confirmation is needed for a successful
drop. Dropping a supported email opens its study link and can accept Asteris's terms;
only drop studies you are authorized to access. The app uses Keystone's JPEG export
and saves the results in Finished, preserving the email and source ZIP in Originals
Archive. The manual **Open Asteris Email** option is available if the automatic
export fails. A link that has expired may require the sender to issue a new share.

Linked emails already in the drop folder when the app starts are not opened
automatically. To import one of those, drop the saved email again with Dad Image Tool
running. Attached images still convert normally on startup.

Other providers' links are not opened automatically. Export JPEGs or a ZIP from
their viewer and drop it into the same folder. Attached pictures still use the
ordinary conversion workflow.
