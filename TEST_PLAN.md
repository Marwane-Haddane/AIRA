# AIRA Desktop App: Manual Test Checklist

How to use:
- Do each step in order. Compare what you see with **Expected**.
- Mark: ✅ ok · ❌ bug · ⚠️ works but ugly/confusing (UI remark)
- Write what you saw in **Remark** (short is fine). Screenshot for ❌ and ⚠️ (save in `test/screens/`, name = test ID, e.g. `B3.png`).
- Then send me the filled file or just paste the ❌/⚠️ lines.

Setup: fresh start of `AIRA.exe` (or `.venv\Scripts\python.exe aira_desktop.py`). Keep `test/dobot.jpeg` ready as a sample photo.

---

## A. Start & window

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| A1 | Launch the app | Window opens in < 10 s, title "AIRA · Dobot Drawing Studio", AIRA icon in taskbar | | |
| A2 | Look at first screen | 3D Dobot visible, no blank/black area, no error popup | | |
| A3 | Resize window to smallest | Stops at min size; nothing overlaps or gets cut off | | |
| A4 | Maximize | Layout fills screen nicely, 3D scene resizes | | |
| A5 | Close window | App fully exits (not in Task Manager after 5 s) | | |

## B. Sidebar & navigation

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| B1 | Hover each sidebar icon | Tooltip shows name (Photo, Create, Camera, Presets, Archive, Teach, Safety, Settings) | | |
| B2 | Click each icon one by one | Its panel opens with smooth animation; previous one closes | | |
| B3 | Click active icon again | Panel closes | | |
| B4 | Switch CAD ↔ Studio mode (top) | Scene look changes, nothing breaks | | |
| B5 | Tabs Plotter / Teach / Safety | Each tab shows its own content | | |

## C. Photo → SVG

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| C1 | Open Photo, load `test/dobot.jpeg` | Photo preview shows; stage "Photo" lights up | | |
| C2 | Style **Clean Line**, run | Stages go Photo → Cutout → Sketch → SVG; line drawing appears; progress visible while waiting | | |
| C3 | Style **AI Coloring** | Result appears, or clear message if no AI key | | |
| C4 | Style **U²-Net** | Result, or clear "model not installed" (no endless spinner) | | |
| C5 | Style **ArtLine** | Same as C4 | | |
| C6 | Trace sketch | SVG paths update in the 3D scene/preview | | |
| C7 | Validate SVG | Message says valid / lists problems | | |
| C8 | Download SVG | Save dialog or file saved; opens fine in a browser | | |
| C9 | Load a non-image file (e.g. .txt) | Friendly error, app keeps working | | |
| C10 | Load a big photo (> 5 MB) | Works or clear error, no freeze | | |

## D. Create

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| D1 | Describe tab: type "a cat with a hat", Generate | SVG drawing of it appears | | |
| D2 | Text tab: type "AIRA", Generate | Text as drawable lines appears | | |
| D3 | Generate with empty box | Button disabled or "type something" message | | |
| D4 | Mic button (Describe) | Mic permission asked once; recording indicator; speech → text in box | | |
| D5 | Mic button (Text) | Same as D4 | | |
| D6 | No AI key set, try D1 | Message tells you to add key in Settings | | |

## E. Camera

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| E1 | Open Camera panel | Webcam live preview | | |
| E2 | Capture photo | Photo goes to Photo → SVG pipeline | | |
| E3 | Camera preset pills (3D views) | 3D view jumps to that angle | | |
| E4 | No webcam / permission denied | Clear message, no freeze | | |

## F. Presets & 3D scene

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| F1 | Presets: Portrait, Rose, Zellige, Logo | Each loads a drawing in the scene | | |
| F2 | Play / Pause | Robot arm animates drawing the path; pause freezes it | | |
| F3 | Toggles HUD / Edges / Toolpath | Each shows/hides its layer | | |
| F4 | Mouse drag / wheel on scene | Orbit and zoom smooth | | |

## G. Archive

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| G1 | Open Archive after doing C2 | Your run listed (photo, sketch, SVG, date) | | |
| G2 | Open a run | Its files show / can be reused | | |
| G3 | Delete a run | Asks confirm; run disappears | | |
| G4 | Restart app, open Archive | Old runs still there | | |

## H. Settings

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| H1 | Open Settings | Shows AI state and voice state | | |
| H2 | Enter account/token, Save | "Saved" message; AI state becomes ready | | |
| H3 | Enter wrong token | Clear error | | |
| H4 | Restart app | Settings kept | | |

## I. Teach & Safety

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| I1 | Teach: record a pose (simulated) | Pose added to list | | |
| I2 | Replay poses | Arm moves through them in 3D | | |
| I3 | Safety checklist | Items can be ticked; clear what each means | | |

## J. Real Dobot (tape paper, keep power switch close)

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| J1 | Connect (header button) | Status turns "connected" in < 5 s | | |
| J2 | Connect with robot unplugged | Clear error, no freeze | | |
| J3 | Pen Up / Pen Down | Pen moves accordingly | | |
| J4 | Draw SVG → confirm dialog | "Draw this SVG on the Dobot?" shows; Cancel = nothing happens | | |
| J5 | Draw small preset | Drawing matches preview, stays on paper | | |
| J6 | Stop job mid-draw | Force-stop requested; no further movement queued. Use physical stop as needed. No automatic pen lift | | |
| J7 | Unplug USB mid-draw | Error shown, app still alive | | |
| J8 | Close app mid-draw | Robot stops | | |
| J9 | Disconnect | Status "disconnected" | | |

## K. Validation changes (start with robot disconnected)

| ID | Step | Expected | ✅❌⚠️ | Remark |
|---|---|---|---|---|
| K1 | Validate a small SVG with the local service running | Paths and physical calibration checked; receipt valid for 15 minutes | | |
| K2 | Tick a setup check, then change paper center, size or either pen height | Validation and all checks reset; Draw disabled | | |
| K3 | Validate a photo, then select a preset or retrace it | Approval cleared; Draw disabled | | |
| K4 | Set pen-up Z 2 and pen-down Z 10, then validate | Physical validation explains height ordering; digital twin preview still available | | |
| K5 | Validate, wait 15 minutes | Physical validation expires; revalidation required | | |
| K6 | Preview an SVG with more than 150 paths | Digital twin usable; physical job blocked with path limit message | | |
| K7 | With supervised hardware, open confirmation, cancel, then reopen | Summary includes paper center/size, both pen heights and speed; cancel sends no job | | |
| K8 | Stop or disconnect during a supervised physical job | Stop requested before link closes; validate and recheck before another job | | |

Automated checks (no hardware, no model downloads):

```powershell
python -m unittest discover -s tests -v
node --test tests/robot_safety_ui.cjs
```

---

## General UI remarks (fill freely)

Write anything that feels not pro: colors, fonts, spacing, icons, wording, things hard to find, too many clicks, slow feedback.

- 
- 
- 
