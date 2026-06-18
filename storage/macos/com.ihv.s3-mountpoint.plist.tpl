<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchDaemon: com.ihv.s3-mountpoint
  Keeps the /Volumes/ihv-s3 mountpoint present for the user-level S3 LaunchAgent.

  Installed by:
    storage/macos/install_s3_mount.sh
    storage/macos/install.sh --only-s3-mount --install-rclone
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.s3-mountpoint</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@DAEMON_SCRIPTS_DIR@@/ensure-s3-mountpoint.sh</string>
        <string>@@S3_MOUNT_POINT@@</string>
        <string>@@USER_NAME@@</string>
        <string>@@GROUP_NAME@@</string>
    </array>

    <key>RunAtLoad</key>
    <true/>

    <!-- Recreate the mountpoint if macOS removes stale /Volumes entries after sleep or reboot. -->
    <key>StartInterval</key>
    <integer>60</integer>

    <key>StandardOutPath</key>
    <string>@@DAEMON_LOGS_DIR@@/ihv-s3-mountpoint.log</string>
    <key>StandardErrorPath</key>
    <string>@@DAEMON_LOGS_DIR@@/ihv-s3-mountpoint.log</string>
</dict>
</plist>
