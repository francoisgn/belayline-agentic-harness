- **The Xcode handoff line is printed only for a project with an Apple target** (#267)
  The session-start hook printed "Cloud session (Linux): no Xcode build here… handoff to the Mac" in every cloud
  session, noise for a project with no Apple target. It now prints it only when an `*.xcodeproj`, `*.xcworkspace`,
  `Package.swift` or `project.yml` exists at the repository root or one level below. A test covers both cases.
  **Action**: none for a project with an Apple target; a project without one stops seeing the line at the next
  `scripts/harness-sync.sh` (vendored copy).
