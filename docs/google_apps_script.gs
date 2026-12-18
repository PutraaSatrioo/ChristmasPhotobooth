/**
 * Google Apps Script Web App untuk Christmas Photobooth
 * Cara pasang:
 * 1. Buka https://script.google.com/ -> New project
 * 2. Paste kode ini, ganti DEFAULT_FOLDER_ID dengan ID folder Google Drive kamu
 * 3. Deploy -> New deployment -> Web app -> Execute as: Me -> Who has access: Anyone
 * 4. Copy URL Web App dan tempel ke GAS_WEBHOOK_URL di .env atau Panel Admin
 */

const DEFAULT_FOLDER_ID = 'ISI_DENGAN_ID_FOLDER_GOOGLE_DRIVE_KAMU';

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);

    // Aksi kirim email susulan untuk link yang sudah ada
    if (data.action === 'send_email' && data.guest_email && data.drive_url) {
      const subject = data.email_subject || ('Selamat Natal! Foto Christmas Photobooth — ' + (data.guest_name || 'Tamu'));
      const body = data.email_body || ('Halo! Unduh foto Natalmu di sini:\n' + data.drive_url);
      MailApp.sendEmail(data.guest_email, subject, body);
      return ContentService.createTextOutput(JSON.stringify({
        success: true,
        email_sent: true,
        drive_url: data.drive_url,
      })).setMimeType(ContentService.MimeType.JSON);
    }

    const parentId = (data.folder_id && data.folder_id.trim()) || DEFAULT_FOLDER_ID;
    const parentFolder = DriveApp.getFolderById(parentId);
    const guestName = (data.guest_name || 'Tamu Natal').replace(/[\\/:*?"<>|]/g, '');
    const shortId = (data.job_id || String(Date.now())).substring(0, 8);

    // Buat subfolder khusus untuk setiap sesi tamu
    const sessionFolder = parentFolder.createFolder('Christmas Photobooth - ' + guestName + ' (' + shortId + ')');
    sessionFolder.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);

    const files = Array.isArray(data.files) && data.files.length > 0
      ? data.files
      : [{ filename: data.filename || 'christmas-frame.jpg', mimeType: data.mimeType || 'image/jpeg', base64: data.base64 }];

    files.forEach(function(item) {
      if (!item || !item.base64) return;
      const decoded = Utilities.base64Decode(item.base64);
      const blob = Utilities.newBlob(decoded, item.mimeType || 'image/jpeg', item.filename || 'photo.jpg');
      sessionFolder.createFile(blob);
    });

    const folderUrl = sessionFolder.getUrl();
    let emailSent = false;
    if (data.guest_email && data.guest_email.indexOf('@') > 0) {
      try {
        const subject = data.email_subject || ('Selamat Natal, ' + guestName + '! Foto Christmas Photobooth Kamu Siap');
        const body = (data.email_body || ('Unduh foto Natal kamu di sini:\n' + folderUrl))
          .replace(/https?:\/\/\S+/g, folderUrl);
        MailApp.sendEmail(data.guest_email, subject, body.indexOf(folderUrl) >= 0 ? body : (body + '\n\n' + folderUrl));
        emailSent = true;
      } catch (mailErr) {
        // Non-fatal: link Drive tetap dikembalikan
      }
    }

    return ContentService.createTextOutput(JSON.stringify({
      success: true,
      drive_url: folderUrl,
      folderUrl: folderUrl,
      email_sent: emailSent,
    })).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      success: false,
      error: String(err),
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
