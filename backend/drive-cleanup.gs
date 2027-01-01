/**
 * SONA XEROX — DRIVE AUTO-CLEANUP (add-on to your existing script)
 * -----------------------------------------------------------------
 * Deletes order PDFs from Google Drive 24 hours after the order,
 * once they are finished (PRINTED, DONE, REJECTED or ERROR).
 * Orders still open (WAITING or NEW) are NEVER deleted — so nothing
 * is lost if the shop PC was off.
 *
 * HOW TO ADD (no redeploy needed):
 *   1. Open your project at script.google.com
 *   2. Paste this whole file BELOW orders-backend.gs (if an older
 *      copy of cleanupOldDriveFiles is there, replace it)
 *   3. Save (Ctrl+S)
 *   4. Left sidebar -> Triggers (alarm-clock icon) -> Add Trigger:
 *        - Function to run:        cleanupOldDriveFiles
 *        - Deployment:             Head
 *        - Event source:           Time-driven
 *        - Type of time trigger:   Hour timer
 *        - Interval:               Every hour
 *      -> Save (authorize again if asked)
 *
 * Notes:
 *   - Deleted files go to your Drive bin, and Google permanently
 *     removes them from the bin automatically after 30 days.
 *   - The Sheet keeps the order history (time, token, phone,
 *     settings) — only the PDF itself is removed. The "File URL"
 *     link will stop working after cleanup, which is expected.
 */

var CLEANUP_AFTER_HOURS = 24;

function cleanupOldDriveFiles() {
  var sheet = getOrdersSheet_();
  var cutoff = Date.now() - CLEANUP_AFTER_HOURS * 3600 * 1000;
  var finished = ['PRINTED', 'ERROR', 'DONE', 'REJECTED'];

  allRows_(sheet).forEach(function (o) {
    if (!o.fileId || !o.time || o.time >= cutoff || finished.indexOf(o.status) === -1) return;

    // look again inside the lock: staff may have tapped a button on this order a moment ago
    var lock = LockService.getScriptLock();
    if (!lock.tryLock(20000)) return;                          // busy: the next hourly run takes it
    try {
      var status = String(sheet.getRange(o.row, 10).getValue());
      if (String(sheet.getRange(o.row, 2).getValue()) !== o.token || finished.indexOf(status) === -1) return;
      try { DriveApp.getFileById(o.fileId).setTrashed(true); } catch (e) {}   // already gone: still mark it
      sheet.getRange(o.row, 10).setValue(status + ' (file deleted)');
      sheet.getRange(o.row, 9).setValue('');                   // clear File ID
      SpreadsheetApp.flush();
    } finally {
      lock.releaseLock();
    }
  });
}
