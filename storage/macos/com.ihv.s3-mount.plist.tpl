<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.s3-mount
  Mounts the configured S3 bucket at /Volumes/ihv-s3 (r/w) via rclone on user login.

  Prerequisites:
    - macFUSE installed: https://osxfuse.github.io
    - rclone installed (see the canonical installer options)
    - ~/.config/ihv/upload.env exists (created by the installer)

  Install:
    storage/macos/install.sh (see storage/README.md for S3 mount options)

  Manual load/unload:
    launchctl bootstrap  gui/$(id -u) ~/Library/LaunchAgents/com.ihv.s3-mount.plist
    launchctl bootout    gui/$(id -u) ~/Library/LaunchAgents/com.ihv.s3-mount.plist
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.s3-mount</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-s3-mount.sh</string>
    </array>

    <!-- Start on login and keep the Finder mount present after rclone exits or network return. -->
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <key>NetworkState</key>
        <true/>
    </dict>

    <!-- Throttle rapid restart loops (e.g. macFUSE not yet available). -->
    <key>ThrottleInterval</key>
    <integer>30</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-s3-mount.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-s3-mount.log</string>
</dict>
</plist>
