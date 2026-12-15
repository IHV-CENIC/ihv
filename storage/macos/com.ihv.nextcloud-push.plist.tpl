<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.nextcloud-push
  Pushes new IHV-UPLOAD files to Nextcloud every 10 minutes, and syncs both shares once a day.
  It holds each server file that the Mac removed. It never deletes a server or local file.
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.nextcloud-push</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-nextcloud-push.sh</string>
    </array>

    <key>StartInterval</key>
    <integer>600</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/nextcloud-push.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/nextcloud-push.log</string>
</dict>
</plist>
