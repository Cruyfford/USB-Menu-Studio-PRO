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
No Cloudflare account or proxy is required. Open Online → Configure TMDB key and enter your TMDB API Read Access Token once. The app validates it against TMDB and stores it with Windows per-user DPAPI. The repository is public: GitHub Actions uses TMDB_API_TOKEN only to verify the credential, never embeds it into distributable EXE or ZIP files. Each installed Windows account needs its own local setup. Enter an empty key in the configuration dialog and confirm to remove it. Do not commit credentials.

### USB HD
Choose USB HD in Output to copy original videos, companion subtitles, menu PNGs and optional motion/music/intro to USB_MENU/menu.json. No DVD conversion or large working folder. Existing USB_MENU is backed up only with consent. Requires matching DiscPlayer-TV Premium USB HD support. DVD/ISO remain available. Menu PNG is 960x540; original video resolution is preserved, playback depends on the device. DVD subtitle burning is disabled in this mode.
