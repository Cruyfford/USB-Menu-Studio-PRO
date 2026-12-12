# USB Menu Studio PRO

Native Windows desktop editor for USB/DVD menus. No browser or local HTTP server.

**Nothing extra to install:** the Windows build ships FFmpeg, spumux and dvdauthor inside its `tools` folder (see `THIRD-PARTY-NOTICES.txt`). Unzip and run `USBMenuStudioPRO.exe`.

Features: 24 templates, 12 button styles, motion backgrounds and music, episode pages with thumbnails, custom sub-menus, remote preview, Arabic/English UI, NTSC/PAL, burned-in subtitles (ASS/SRT with embedded MKV fonts, or bitmap PGS/DVD), audio-language choice, export progress and cancel.

Build via GitHub Actions; check workflow status before using artifacts. Hardware playback and USB auto-launch on Android TV require separate testing.

## V4 preview
- 100 editable theme variants (24 original + 76 new), 200 button preset combinations, 16 original static backgrounds, existing motion and music assets, two original navigation sounds.
- Seven focus effects in remote preview. DVD-Video export preserves normal static highlight; animated selection and navigation sounds require a future compatible TV player.
- TMDB episode titles/stills: add your own video files, sort if needed, enter a TMDB API read access token, choose series, season and first episode. The token is encrypted locally with Windows DPAPI for the current user. This product uses the TMDB API but is not endorsed or certified by TMDB. Follow TMDB terms for image use. Local thumbnails remain available.
- Online search/import is optional; only import assets you have permission to use.

### Direct TMDB connection
No Cloudflare account or proxy is required. GitHub Actions reads TMDB_API_TOKEN and generates a build-only module included in the EXE; the secret is not committed or printed. A user may override the built-in credential via Online → Configure TMDB key, with local Windows DPAPI storage. Removing the override restores the built-in key. Supports API Read Access Token or v3 API key. WARNING: the built-in credential is extractable from distributed binaries; use a dedicated revocable credential and only distribute to intended users.

### USB HD
Choose USB HD in Output to copy original videos, companion subtitles, menu PNGs and optional motion/music/intro to USB_MENU/menu.json. No DVD conversion or large working folder. Existing USB_MENU is backed up only with consent. Requires matching DiscPlayer-TV Premium USB HD support. DVD/ISO remain available. Menu PNG is 960x540; original video resolution is preserved, playback depends on the device. DVD subtitle burning is disabled in this mode.

USB HD folder names default to the disc title; enter a custom name in Export → USB HD folder name. Multiple menus may coexist. A selected TMDB series poster or exact title lookup is copied into the export as cover.jpg/png/webp (fallback: rendered menu). The manifest references it; the updated TV browser displays it offline. Existing USB_MENU folders remain supported. Unrelated directories cannot be replaced; existing menus can be backed up explicitly.

In USB HD Export, choose a custom cover image (PNG/JPG/WebP/BMP) or reset to automatic TMDB artwork. The manual image is scaled proportionally, stored as cover.png, and takes priority over TMDB.

Episode renaming: select a single episode and click Rename episode, double-click its list entry, or press F2 while the list has focus. The display name is stored in the project, updates linked menu buttons and USB HD manifest names, and leaves source media unchanged. Clear the name to restore the automatic filename-derived label.

Custom button artwork (Choose button PNG) now preserves the full image and transparency without a dark overlay or clipping to the preset shape. Text is centered; episode thumbnails retain their separate caption strip. The fix applies to editor preview, rendered PNG, DVD and USB HD menu export.

Per-button typography: choose a button, set its independent font size (0 = automatic), horizontal and vertical pixel offsets, or enable Drag text only to move the label with the mouse. Scroll in text mode (or Ctrl+wheel) to change size. Reset restores automatic sizing and centered/default caption position. Text settings persist in projects and apply to all rendered export formats.

Custom PNG button images now stretch to fill the chosen button width and height automatically; the selection follows the dominant transparent silhouette, with an approximate alpha contour, not the old preset rectangle. Built-in shapes export their exact outline points to USB HD and DVD highlights. Re-export existing projects and update the TV APK for the new outline data.

Automatic Episodes 1, Episodes 2, etc. headings are hidden on rendered episode menus in preview and export. Editor page names remain available for navigation. Main and custom menu titles are unchanged.
