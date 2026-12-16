/**
 * Google Apps Script — Nhan video dat >= 96 diem tu Vibe Content Studio va luu thang vao Google Drive
 * Cach dung (mat 60 giay, khong can API key):
 * 1. Mo https://script.google.com -> New project -> Dan toan bo code nay vao.
 * 2. Bam Deploy -> New deployment -> Chon loai: Web app.
 * 3. Execute as: Me | Who has access: Anyone -> Bam Deploy va cap quyen Google Drive.
 * 4. Copy link Web app (dang https://script.google.com/macros/s/.../exec) dan vao Buoc 3 cua Vibe Content Studio.
 */
function doPost(e) {
  try {
    var payload = JSON.parse(e.postData.contents);
    var folderName = payload.folderName || "VibeContentStudio_Passed";
    var folders = DriveApp.getFoldersByName(folderName);
    var folder = folders.hasNext() ? folders.next() : DriveApp.createFolder(folderName);

    var bytes = Utilities.base64Decode(payload.base64);
    var blob = Utilities.newBlob(bytes, payload.mimeType || "video/webm", payload.fileName || ("vibe-" + Date.now() + ".webm"));
    var file = folder.createFile(blob);

    return ContentService.createTextOutput(JSON.stringify({
      ok: true,
      id: file.getId(),
      name: file.getName(),
      url: file.getUrl()
    })).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      ok: false,
      error: String(err)
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
