This is a Blood package (`package.blood` + `.blood` files).
Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide list` for all topics.
Run `blood check` and `blood test` after edits (both auto-sync disk).

## Ship macOS first

When a release is authorized, publish the Mac build as soon as its own checks, Developer ID signing, Apple notarization and final ZIP verification pass. **Never wait for Windows, Linux or their CI jobs to ship a ready Mac build.** Publish the Mac download, matching sources and checksums, then verify the public download, CDN and in-app update.

Keep the previous stable downloads and install scripts usable for platforms still testing. Finish their checks independently, add their verified packages and signatures to the same release, refresh checksums and release notes, and run the CDN publish workflow again. Never distribute a local preview or an unsigned test build.
