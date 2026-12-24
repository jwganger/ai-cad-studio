# Security and disclosure

Use GitHub private vulnerability reporting if enabled or an existing private contact with the owner. Avoid public issues for vulnerabilities, internal paths, private parts and credentials. Provide the revision, affected boundary, expected behavior and a minimal synthetic reproduction. Never send keys or authentication state.

## Boundaries

The local desktop trusts processes on its Windows account. Use a dedicated trusted workstation. Keep loopback private. Host, origin and session checks complement Windows permissions. They do not isolate hostile software on the PC. Phone pairing is opt-in on a private IPv4 interface and uses HTTPS. The hosted Next.js relay has a different trust boundary and needs independent secrets. Disable the bridge before recovery or suspected compromise. Revoke phone access, rotate affected secrets through their issuer and review the spending ledger. Never replay a billed job to test connectivity.

The repository contains fictional identities and intentionally empty environment examples. The mocked provider marker and synthetic price window exist only for tests. The scanner checks filenames and high-confidence text patterns without displaying values. Inspect the full diff, binaries, dependency licenses and each commit before publishing. A clean pattern scan cannot prove absence of private content. Do not include diagnostics, backups or a local environment in a public report.

## Open dependency finding

The local audit on 2026-12-24 identified [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) in Pillow 13.0.0. No fixed release was listed. Studio blocks imports of PIL.ImageMath and PIL._imagingmath during startup and in its still-image decoder. This reduces exposure in the covered processes. The installed library remains affected. Avoid evaluating untrusted expressions or running independent scripts against untrusted inputs. The dependency job reports failure while the finding remains. Recheck updated wheels against capture, thumbnails and geometry before promotion. No scanner exception has been added.

## Image handling and patch review

Studio checks declared image types and signatures, verifies each file and decodes a single JPEG, PNG or WebP frame in a separate Python process with a reduced environment. The decoder limits inputs to 100 MiB and 40 million pixels. Individual entry points can apply lower limits. Two concurrent decodes are permitted per parent process. Timeouts and worker failures reject the input. Process separation limits the effect of decoder crashes. It provides no Windows account isolation.

With daily maintenance enabled, Studio queries the public GitHub advisory. When a fix is listed it can download a compatible wheel from PyPI, verify its published SHA-256 digest and run a temporary compatibility trial under the current account. The trial executes package code and leaves the installed environment unchanged. Set DESIGN_DISABLE_DAILY=1 before startup to disable daily maintenance and these automatic checks. Review the candidate, rerun the audit and test the full application before changing the pin.
