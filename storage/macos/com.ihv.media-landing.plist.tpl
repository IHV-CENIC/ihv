<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.media-landing
  Copies each new IHV-UPLOAD file to S3 every 5 minutes, once the file stops changing.
  It never moves or deletes a file.
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.media-landing</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-media-landing.sh</string>
    </array>

    <key>StartInterval</key>
    <integer>300</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/media-landing.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/media-landing.log</string>
</dict>
</plist>
