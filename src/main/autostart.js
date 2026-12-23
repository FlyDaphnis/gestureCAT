const { app } = require('electron');

// In development on macOS the executable is Electron.app, not DeskCat.app.
const canAutostart = process.platform !== 'darwin' || app.isPackaged;

function applyAutostart(enabled) {
  if (!canAutostart) return;
  app.setLoginItemSettings({
    openAtLogin: !!enabled,
    path: process.execPath,
    args: [],
  });
}

module.exports = { applyAutostart, canAutostart };
