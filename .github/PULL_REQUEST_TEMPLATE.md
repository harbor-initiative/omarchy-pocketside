## What and why

<!-- What changes, and what problem it solves. Link an issue if there is one. -->

## Checklist

- [ ] I read [CONTRIBUTING.md](../CONTRIBUTING.md) and my commits have DCO sign-off (`git commit -s`).
- [ ] No private data, secrets or unsupported claims are included (see "No private data" in CONTRIBUTING.md).
- [ ] Media additions/updates use made-up data, metadata stripped, alt text/captions, `docs/media/manifest.json`,
      and stay within the documented budgets (no full-resolution video in the repo).
- [ ] New source files have the two-line SPDX / Rights-Reserved header.
- [ ] Tests run: <!-- paste commands and results; name any skipped tests and why -->
- [ ] User-visible changes update the matching `docs/` page; release-visible changes update `CHANGELOG.md`.
- [ ] Version changes touch `manifest.json`, `phone/VERSION` and `service/version.py` together; protocol changes
      bump `PROTO` in `service/version.py`.
- [ ] No new dependencies, symlinks, build output or runtime state are added.
