# ERA V2 — Command Reference (Windows 10/11)

This file lists **voice/text commands** you can say/type to ERA (Era) for the system features added:
- Desktop control (open apps/sites, quick settings)
- System monitoring
- Screenshots (custom filename)
- Internet speed test
- Latest news (NewsAPI.org)
- Gmail sending (Chrome automation)
- WhatsApp sending (WhatsApp Desktop automation)
- Power controls (shutdown/restart/sleep)
- Screen recording + voice recording (ffmpeg)
- YouTube + Spotify playback (opens in browser)
- System volume controls
- File manager control (project-only operations)

> Notes
- “Confirmations”: **Power + Delete** require confirmation (per your policy).
- “Send Gmail/WhatsApp”: may bypass confirmation only if you clearly say **“send/bhej do”** and provide **recipient + message/body** explicitly.
- Outputs are saved under: `projects/<ProjectName>/recordings/`
  - screenshots: `recordings/captures/`
  - screen recordings: `recordings/screen/`
  - voice recordings: `recordings/voice/`

---

## 0) Setup prerequisites

### NewsAPI Key
Set environment variable:
- `NEWSAPI_KEY=YOUR_NEWSAPI_KEY`

### ffmpeg.exe location (required for recording)
Place:
- `era_v2/ffmpeg/ffmpeg.exe`

---

## 1) System Monitoring

**Commands**
- “Show system status”
- “Show CPU usage”
- “Show RAM usage”
- “Show disk usage”
- “Show top processes”
- “Show network usage”
- “Show battery status”

**What you’ll see**
- CPU/RAM/Disk/Network/Battery + top processes (best effort).

---

## 2) Open Websites (Default Browser / Chrome)

**Open any website**
- “Open https://google.com”
- “Open google.com”
- “Open my website example.com”

**Open common destinations**
- “Open Gmail”
- “Open Canva”
- “Open Google Slides”
- “Open GitHub”
- “Open LinkedIn”
- “Open YouTube”
- “Open Spotify”

---

## 3) Screenshot (custom filename)

**Commands**
- “Take a screenshot”
- “Take a screenshot and save as `home_screen`”
- “Take screenshot named `meeting_01`”
- “Screenshot monitor 2 and save as `work`” *(monitor selection may depend on UI or tool args)*

**Saved to**
- `projects/<ProjectName>/recordings/captures/<filename>.png`

---

## 4) Internet Speed Test

**Commands**
- “Check my internet speed”
- “Run speed test”
- “Test download and upload speed”

**Returns**
- ping, download Mbps, upload Mbps

---

## 5) Latest News (NewsAPI.org)

**Commands**
- “Tell me the latest news”
- “Show latest news about AI”
- “Get headlines in India”
- “Get top headlines for US”
- “Search news for Tesla”
- “Get everything about cybersecurity” *(uses NewsAPI `everything` endpoint and requires a query)*

**Notes**
- Requires `NEWSAPI_KEY` environment variable.
- NewsAPI free plan has rate limits.

---

## 6) Send Gmail (Chrome automation)

**Commands (examples)**
- “Send an email to abc@gmail.com subject Meeting body Let’s meet at 6 PM”
- “Send mail to abc@gmail.com: Subject = Invoice, Body = Please find attached”
- “Bhej do email to abc@gmail.com subject Hello body Kaise ho”

**Important**
- This uses **Chrome + Gmail UI automation**.
- You must already be logged into Gmail in your Chrome profile.
- Gmail UI changes can break selectors; if it fails, retry after opening Gmail manually once.

**Confirmation rule**
- May bypass confirmation only if:
  - you explicitly say **send/bhej do**
  - AND provide **to_email + body** clearly

---

## 7) Send WhatsApp Message (WhatsApp Desktop)

**Commands (examples)**
- “Send WhatsApp to Rohan: I’m coming in 10 minutes”
- “Bhej do WhatsApp message to Family Group: Dinner at 9”
- “Send message to group College Friends: Notes please”

**Important**
- Uses WhatsApp Desktop app UI automation (best-effort).
- WhatsApp must be installed and logged in.
- Group/Contact selection depends on chat name matching.

**Confirmation rule**
- May bypass confirmation only if:
  - you explicitly say **send/bhej do**
  - AND provide **chat + message** clearly

---

## 8) Power Controls (confirmation mandatory)

**Commands**
- “Shutdown my PC”
- “Restart my PC”
- “Put the PC to sleep”
- “Log off”
- “Cancel shutdown”

**Rule**
- ALWAYS requires confirmation.

---

## 9) Screen Recording + Voice Recording (ffmpeg)

### Screen recording (with mic)
**Commands**
- “Start screen recording”
- “Start screen recording with voice”
- “Start screen recording 30 fps”
- “Stop recording”

**Saved to**
- `projects/<ProjectName>/recordings/screen/*.mp4`

### Voice-only recording
**Commands**
- “Start voice recording”
- “Stop voice recording”

**Saved to**
- `projects/<ProjectName>/recordings/voice/*.m4a`

**Notes**
- Requires `era_v2/ffmpeg/ffmpeg.exe`
- Mic selection can be done from System window (List mics).

---

## 10) YouTube songs (play in browser)

**Commands**
- “Play YouTube song Kesariya”
- “Play on YouTube Arijit Singh”
- “Open this YouTube link https://youtube.com/...”

**What happens**
- Opens YouTube search or the URL in browser.

---

## 11) Spotify songs (play in browser)

**Commands**
- “Play Spotify song Blinding Lights”
- “Play on Spotify Arijit Singh”
- “Open this Spotify link https://open.spotify.com/...”

**What happens**
- Opens Spotify Web search or the URL in browser.

---

## 12) System Volume Controls

**Commands**
- “Increase volume”
- “Decrease volume”
- “Mute volume”
- “Unmute volume”
- “Set volume to 50 percent”
- “Toggle mute”

**Notes**
- Uses `pycaw` if available; otherwise keyboard media key fallback.

---

## 13) Windows Quick Settings / Panels

**Commands**
- “Open quick settings”
- “Open notification center”
- “Open settings”
- “Open connect/cast”
- “Open clipboard history”
- “Open emoji panel”
- “Open snipping tool overlay”
- “Focus system tray”
- “Toggle night light” *(best-effort, not guaranteed)*

---

## 14) File Manager Controls (project-only; delete confirmation mandatory)

### List files
- “List files”
- “List files in folder cad”
- “Find *.png in project”

### Open in Explorer
- “Open recordings folder”
- “Open cad folder”

### Delete (confirmation mandatory)
- “Delete file recordings/captures/test.png”
- “Remove folder recordings/voice” *(confirmation mandatory)*

**Rule**
- Delete ALWAYS requires confirmation.

---

## 15) Quick link commands (social + tools)

- “Open my GitHub”
- “Open LinkedIn”
- “Open Canva”
- “Open Google Slides”
- “Open Gmail”
- “Open YouTube”
- “Open Spotify”

(These map to “common destinations”.)

---

# Troubleshooting

## Recording doesn’t start
- Ensure `era_v2/ffmpeg/ffmpeg.exe` exists.
- Try “List mics” in System window and select a mic device.
- Some systems require running the app with permissions.

## News errors
- Ensure `NEWSAPI_KEY` is set.
- Free plan may block some endpoints/params.

## WhatsApp send fails
- Ensure WhatsApp Desktop is running and logged in.
- Chat name must match.
- UI automation can break if WhatsApp changes its UI.

## Gmail send fails
- Open Gmail in Chrome once and login, then retry.
- Keep Chrome installed; Playwright uses Chrome channel for best compatibility.