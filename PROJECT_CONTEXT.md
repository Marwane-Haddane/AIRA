# PROJECT_CONTEXT.md — AIRA / Dobot

## 0. Verified local update — 2026-12-15

This section supersedes historical safety findings and the unknown-local-state notes below. The rest of this handover is retained as migration history, including proposed roadmap items that remain unimplemented.

- Actual checkout: `C:\1Project\some robots\prj\dobot`, branch `main`. Baseline commit `c2360d343df7f23acfc5fbc8279794877b9d9a12` matched `git ls-remote origin refs/heads/main` at inspection. Existing untracked `.claude/` and the coloring-page research report were preserved.
- Confirmed stale frontend validation after preset/calibration changes and inverted pen-height acceptance in the baseline source; fixed locally in `dobot_service.py` and the main studio HTML.
- New read-only `POST /api/validate` checks the exact normalized drawing and six settings (paper X/Y/size, pen up/down Z, speed). It issues an unpredictable, single-use receipt valid for 15 minutes, stored in service memory (at most 32 receipts). Restart, stop, expiry or reuse invalidates receipts. `/api/draw` rechecks the receipt fingerprint, confirmation, all four physical checks, finite numbers, bounds, reach and path limits before creating a worker. Legacy boolean-only validation requests are rejected.
- Frontend drawing/preset/calibration changes revoke physical approval, reset setup checks and close confirmation. Late validation responses cannot approve a changed job. Confirmation shows and freezes paths/settings. Sending consumes the UI approval. Digital twin preview remains available if service validation fails; physical drawing stays disabled.
- Pen-up Z must be strictly above pen-down Z. Existing setup ranges, 320 mm XY reach, 1–150 paths and 2–12,000 points per path remain enforced. These software limits are not a complete collision model or hardware calibration certificate.
- Disconnect now requests force-stop before closing the serial link; worker initialization and movement submission check cancellation under the serial lock. Stop revokes receipts, prevents later queue submissions and does not automatically lift the pen.
- Validation: 14 Python unittest cases (including loopback HTTP integration) and 8 Node UI regression cases pass; all serial I/O is mocked. Browser smoke check: studio rendered; ticking a setup check showed 1/4, editing pen-up height reset it to 0/4, and physical Draw remained disabled with USB disconnected.
- No physical robot connection/motion, portrait inference benchmark, installer build or offline-startup verification was performed. CDN startup dependencies, profiles, event mode and branding remain future work.
- Changes are local and uncommitted in AIRA; no release or deployment was made. See `README.md` and `TEST_PLAN.md` for updated behavior and regression commands.

**Handover date:** 2026-12-15. **ChatGPT project name:** `dobot`. **Product:** AIRA. **Owner:** Marwane Haddane. **Repository:** https://github.com/Marwane-Haddane/AIRA (branch `main`).

## 1. Overview
AIRA is an experimental Windows robotics application built at RoboGenius Robotics Lab, ENSA Fès. It converts a photograph or creative input into pen strokes, previews the drawing on a Three.js digital twin, and sends an explicitly approved job to a Dobot Magician Classic over USB serial. The desired outcome is a reliable, visually polished portrait-drawing demonstration and portfolio product. Keep AIRA distinct from Moru Dots and other projects.

## 2. History and decisions
- 2026-12-03 21:11 UTC — “Project Improvement Ideas”: user requested project analysis and improvements. Prior audit reported Clean Line processing around 10 seconds on a synthetic image and 45 seconds on a repository sample. Out-of-paper and 151-path jobs were rejected; inverted pen heights were accepted and approval could remain active after preset/calibration changes. Recommendations: bind approval to exact drawing and calibration, improve offline startup, guided UI, drawing quality/time profiles, event mode and SVG import/edit/reopen. These were recommendations, not confirmed implementations.
- 2026-12-09 07:59 UTC — “Generate four logos”: user requested four app logo concepts, then a shimmer on the attached logo inspired by the ChatGPT app logo animation in photo 3. Original reference images and generated outputs are not available as transferable files here. Final logo selection and implementation are unverified.
- 2026-12-14 — prior GitHub/CV discussion identified AIRA as a robotics/local AI portfolio project: Windows control, digital twin, USB serial, image-to-trajectory processing.
- 2026-12-15 — migration request. Live GitHub root listing and README inspected. The README describes additional capabilities including AI Coloring, archive, Create, voice and installer. Their exact introduction dates and local implementation state are unknown.

## 3. Progress and status
Repository-documented capabilities (not independently executed during migration):
- Photo upload/webcam capture, MediaPipe segmentation, sketch approval, SVG tracing and validation.
- Clean Line offline engine; U²-Net Portrait Sketch and optional ArtLine in source mode; cloud FLUX.2 AI Coloring with automatic Clean Line fallback.
- Three.js GLB twin, Cartesian inverse kinematics, J1–J3 controls, four camera presets, plotting speed 1×–12×, GLB export.
- Built-in portrait study, guilloché spirograph rose, Moroccan zellige and calibration grid. README examples: 754-point zellige, 1,531-point spirograph, 5,024-point AI portrait; 130 × 130 mm paper. Screenshots were taken without robot connected.
- Create panel: Describe, single-line Write text fonts, offline Whisper base voice; Arabic/French/English speech support, English translation for Describe. Fonts cover Latin, Greek and Cyrillic, not Arabic.
- Archive of photo, sketch, SVG, date and processing time; download/delete.
- Guarded serial drawing, progress and stop; Windows desktop wrapper and installer scripts; standalone SVG generator.
Pending: verify local source vs GitHub, reproduce December safety findings, test physical motion under supervision, verify Windows installer, finish branding and determine which improvement proposals are already implemented. No fresh runtime tests were performed for this handover.

## 4. Files and resources
Verified root listing on GitHub main (relative paths):
```
.env.example
.gitignore
ARTLINE_SETUP.md
PORTRAIT_SKETCH_SETUP.md
README.md
TEST_PLAN.md
Build-Desktop.ps1
Build-Installer.ps1
Run-RoboGenius.ps1
Setup-ArtLine.ps1
Setup-Clean-Line.ps1
Setup-Portrait-Sketch.ps1
RoboGenius_Dobot_AI_Portrait_Project_Dossier.pdf
aira_desktop.py
aira_launch.html
artline_runner.py
dobot_magician_classic_digital_twin.glb
dobot_service.py
model_manager.py
portrait_sketch_runner.py
requirements.txt
robogenius_dobot_magician_3d_digital_twin_studio.html
docs/
installer/
portrait_lineart/
reports/
svg gen/
```
README identifies `portrait_lineart/vectorize.py`, `cloud_ai.py`, `create.py`, `archive.py`; `installer/AIRA.iss`; `svg gen/server.py`, `svg gen/requirements.txt`, `svg gen/README.md`; `docs/readme/` screenshots. Nested inventory is not exhaustive. The dossier exists but its contents were not read. The current conversation file listing returned no files. Exact original Windows checkout path and Google Drive links are unknown.

## 5. Links
- Repository: https://github.com/Marwane-Haddane/AIRA
- README: https://github.com/Marwane-Haddane/AIRA/blob/main/README.md
- Installer release link documented by README: https://github.com/Marwane-Haddane/AIRA/releases/latest (release asset not independently checked)
- Main local studio: http://127.0.0.1:8767/
- Standalone studio: http://127.0.0.1:8766/
- U²-Net Portrait Sketch: https://huggingface.co/litert-community/U2Net-Portrait-Sketch-LiteRT
- ArtLine: https://github.com/vijishmadhavan/ArtLine
- Informative Drawings ONNX: https://huggingface.co/rocca/informative-drawings-line-art-onnx
- YuNet: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- BiSeNet: https://github.com/yakhyo/face-parsing
- U²-Net: https://github.com/xuebinqin/U-2-Net
- rembg: https://github.com/danielgatis/rembg
- FLUX.2: https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/
- Whisper: https://huggingface.co/Systran/faster-whisper-base ; https://github.com/SYSTRAN/faster-whisper
- Hershey fonts: https://github.com/apshu/HersheyFonts
- Inno Setup: https://jrsoftware.org/isinfo.php

## 6. People and organizations
Marwane Haddane is the credited developer and RoboGenius president (2026–2027). RoboGenius Robotics Lab at ENSA Fès is the project setting. No additional AIRA collaborators, hardware custodians, sponsors or contact details are verified. Do not infer that other club-event participants worked on AIRA.

## 7. Technical architecture and setup
Windows 10/11 x64, Python 3.13 main environment, Python 3.8 optional ArtLine, Python 3.12 standalone SVG environment. Browser UI uses Three.js, Tailwind, MediaPipe and SVG tracer; local Python service uses model runners and guarded serial bridge. Desktop uses Edge WebView2 and PyInstaller; Inno Setup 6 builds installer. Main service binds loopback 127.0.0.1:8767; standalone binds loopback port 8766. Dobot binary frames use `0xAA 0xAA`, length, payload, checksum; invalid checksums rejected.

Pipeline: photo → segmentation/cutout → AI sketch → operator approves → trace SVG → validate paper placement → digital twin preview → four physical checks + explicit confirmation → USB serial drawing. Checks: workspace, pen, clearance, operator present. Connection should read pose only, not start motion. Stop must remain available. Never bypass these guards.

Documented endpoints: GET `/api/status`, `/api/artline/status`, `/api/portrait-sketch/status`; POST `/api/portrait-sketch`, `/api/artline`, `/api/connect`, `/api/disconnect`, `/api/draw`, `/api/stop`. Inspect current service for additional endpoints and exact payloads.

### Main source setup (README commands)
```powershell
powershell -ExecutionPolicy Bypass -File .\Setup-Clean-Line.ps1
powershell -ExecutionPolicy Bypass -File .\Setup-Portrait-Sketch.ps1
.\Run-RoboGenius.ps1
# Optional:
powershell -ExecutionPolicy Bypass -File .\Setup-ArtLine.ps1
```
Clean Line downloads four models (~250 MB): BiSeNet face parsing, U²-Net human matte, Informative Drawings, YuNet. Portrait Sketch downloads ~176 MB LiteRT model into `models/`; ArtLine ~356 MB checkpoint, separate `.artline-venv`. Main `.venv` and weights excluded from Git. Read scripts before running. The UI still depends on CDN libraries, so offline inference does not mean fully offline startup.

### Desktop and installer
```powershell
.venv\Scripts\python.exe aira_desktop.py
powershell -ExecutionPolicy Bypass -File .\Build-Desktop.ps1
winget install JRSoftware.InnoSetup
powershell -ExecutionPolicy Bypass -File .\Build-Installer.ps1 -Version 1.0.0
```
`1.0.0` is a documented example, not verified current version. Build output `dist\AIRA\AIRA.exe`; installer `installer\Output\AIRA-Setup-<version>.exe`; installed location `%LOCALAPPDATA%\Programs\AIRA`. README describes ~500 MB installer, per-user installation, no Python needed; ArtLine and U²-Net Portrait Sketch not included in desktop build. Unsigned installer may trigger SmartScreen; verify provenance before running.

### Standalone SVG studio
```powershell
py -3.12 -m venv .svg-gen-venv
.\.svg-gen-venv\Scripts\python.exe -m pip install --upgrade pip
.\.svg-gen-venv\Scripts\python.exe -m pip install -r ".\svg gen\requirements.txt"
.\.svg-gen-venv\Scripts\python.exe ".\svg gen\server.py"
```
Optional `--port 8770`. First launch downloads models; CPU inference. Keep environments separate.

### Cloud and privacy
AI Coloring/Describe use FLUX.2 [klein] on Cloudflare Workers AI; configure via Settings or local `.env` based on `.env.example`. Never transfer credentials in this document. README estimates 10,000 neurons/day and ~90 drawings/day; current quota not verified. Reset documented as 00:00 UTC. AI Coloring sends the cropped image off-device; local modes do not. Obtain consent for visitor photos and archive retention. Offline fallback is Clean Line. `archive/` is git-ignored; uninstall reportedly retains archive and `.env`.

### Licensing
README says AIRA has no chosen source license. BiSeNet weights trained on CelebAMask-HQ are described as non-commercial research/education only. Check all model and library terms before redistribution or commercial launch. U²-Net Portrait Sketch Apache-2.0, ArtLine upstream MIT, Whisper MIT, Hershey package MIT and font data public domain according to README.

## 8. User preferences and working method
User communicates informally in English, often wants practical implementation and step-by-step instructions. French is useful for CV/academic material. For AIRA specifically: improve actual product, preserve existing functionality, four logo concepts and shimmer inspired by ChatGPT logo. Do not assume final colors or selected logo. Proposed working method for new AI: inspect current local code, identify real gaps, make incremental changes, verify with tests and screenshots, disclose untested behavior. Local/offline capability is important; cloud features may coexist with a clear fallback and privacy disclosure.

## 9. Problems and solutions
Historical audit (2026-12-03; re-test before claiming current defects): stale approval after drawing/preset/calibration change → bind validation to immutable job and calibration fingerprint; inverted pen heights accepted → enforce correct coordinate ordering for actual hardware and reject unsafe settings; out-of-paper and 151-path jobs rejected → retain guards, verify exact limit in source. Clean Line slow on some photos → benchmark, show progress and offer profiles. Physical drawing and Windows build were not verified in that audit.

README troubleshooting: port conflict → `$env:ROBOGENIUS_PORT = '8771'`; cloud unavailable → check configuration/connectivity/quota, use Clean Line; missing/sparse Clean Line → rerun setup and restart; missing Portrait Sketch/ArtLine → corresponding setup script; microphone → permissions and Whisper Ready status; camera → loopback URL, permissions, close competing apps; missing Dobot port → check USB and serial driver, refresh; standalone slow first run → model download/warmup. These are documented remedies, not freshly tested fixes.

## 10. Prioritized roadmap (proposed, not approved implementation)
1. Establish baseline: locate actual local checkout, record git status/branch/commit, compare with remote, read README/TEST_PLAN/service/UI and preserve uncommitted changes. Run tests with robot disconnected.
2. Safety: reproduce stale validation and inverted height issues; bind approval to exact paths, calibration and settings; test invalidation, bounds, empty jobs, path limits, stop and disconnect behavior. Require supervised physical checks before motion.
3. Reliability: vendor browser dependencies for offline startup, verify model readiness and fallback, benchmark representative portraits and installer on clean Windows.
4. UX: guided photo→sketch→SVG→preview flow; Quick/Standard/Detailed profiles with stroke count and estimated drawing time; retain manual controls.
5. Branding: recover logo references, choose final concept, implement subtle shimmer and reduced-motion option, verify icon and installer branding.
6. Event mode: simple visitor workflow, consent, queue/ETA, archive controls, operator-only physical approval. Evaluate SVG import/edit/reopen/export against existing archive features; avoid duplicate implementation.
7. Release: regression test, supervised hardware validation, check licensing and privacy, package and document verified release; prepare demo/portfolio material.

## 11. Missing information and manual transfer checklist
- [ ] Exact existing Windows folder path, local branch/commit, uncommitted changes and local-only source.
- [ ] Full GitHub checkout including nested files; repository PDF dossier and reports; actual test results and current release assets.
- [ ] Original December 3 and December 9 conversations, three attached logo references and any generated logo files; final design selection.
- [ ] Local models, custom assets, calibration profiles, test fixtures, installer artifacts, and logs if not reproducible from GitHub.
- [ ] `archive/` only if needed and with permission to transfer portrait photos; sanitize personal data.
- [ ] Hardware details: serial driver, COM port, firmware, physical paper origin/size, pen calibration, workspace constraints, test videos.
- [ ] Any Google Drive links, project instructions, collaborator details and other historical chats not retrieved here.
- [ ] Reconnect GitHub on new ChatGPT account if needed. Configure Cloudflare credentials privately on local machine; do not upload `.env`, API tokens, passwords or private keys.

## 12. Migration and restart instructions
Suggested local path (new path, NOT original verified path): `C:\1Project\AIRA`. If existing checkout exists, use it instead; do not overwrite it.
```powershell
Set-Location 'C:\1Project'
git clone https://github.com/Marwane-Haddane/AIRA.git AIRA
Set-Location '.\AIRA'
git status --short
git branch --show-current
git rev-parse HEAD
```
Copy this Markdown into the checkout root if desired. In new ChatGPT account create project `dobot — AIRA`, upload this file and relevant original references. For local coding, open the existing AIRA folder in Codex or IDE. Do not assume ChatGPT project creation copies local files or old account chats.

### Paste into new AI project instructions
You are continuing my AIRA/Dobot project. Read PROJECT_CONTEXT.md and the actual repository before changing anything. Treat the handover as historical context, not proof that every feature works. Use my existing local checkout if available; preserve uncommitted changes. Verify current branch, architecture, dependencies and tests, then report discrepancies and prioritize safety and reliability. Do not move the physical robot without explicit operator approval and all physical checks. Never expose credentials or private portrait data. Keep existing working features and avoid duplicate implementations. Give practical steps, test evidence, and update the handover after important changes. Ask only for missing information that cannot be recovered from the source.

## 13. Provenance and limitations
Sources: accessible project conversation summaries (December 3 and 9), retrieved prior project/CV context (December 14–15), live GitHub root directory and README fetched December 15. No complete raw conversation export, local filesystem access, recursive repository audit, dossier content inspection, or physical tests were available in this handover. The roadmap and suggested path are assistant proposals. No credentials included. Repository and local code may differ; README describes behavior but is not independent proof.
