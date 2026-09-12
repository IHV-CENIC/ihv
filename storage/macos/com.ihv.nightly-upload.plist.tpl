<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.nightly-upload
  Runs upload_ihv_data.sh nightly at 02:00 to copy LOCAL_DIR → S3 without remote deletion.
  The Sunday run also performs the Saturday-night read-only content audit.

  Prerequisites:
    - awscli v2 installed (brew install awscli)
    - ~/.config/ihv/upload.env exists and sets LOCAL_DIR, S3_BUCKET, credentials, etc.

  Install:
    storage/macos/install.sh

  Manual trigger:
    launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload

  Manual load/unload:
    launchctl bootstrap  gui/$(id -u) ~/Library/LaunchAgents/com.ihv.nightly-upload.plist
    launchctl bootout    gui/$(id -u) ~/Library/LaunchAgents/com.ihv.nightly-upload.plist
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.nightly-upload</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-nightly-upload.sh</string>
    </array>

    <!-- Run nightly at 02:00. -->
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>2</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-nightly-upload.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-nightly-upload.log</string>
</dict>
</plist>
