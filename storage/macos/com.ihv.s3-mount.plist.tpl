<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.s3-mount
  Mounts the configured S3 bucket at /Volumes/ihv-s3 (r/w) via rclone on user login.

  Prerequisites:
    - macFUSE installed: https://osxfuse.github.io
    - rclone installed (or let install_s3_mount.sh install it)
    - ~/.config/ihv/upload.env exists (created by the installer)

  Install:
    storage/macos/install_s3_mount.sh
    storage/macos/install.sh --only-s3-mount --install-rclone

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

    <!-- Start on login and restart after crashes or network-return events. -->
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <!-- Restart on unexpected exit and when the network comes back after sleep or roaming. -->
        <key>SuccessfulExit</key>
        <false/>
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
