# Code signing

The Windows files are **not signed yet**. SmartScreen may show "Windows protected your PC" with an
unknown publisher; **More info**, then **Run anyway** starts the program. With Smart App Control
on, Windows 11 may block it with no way to continue: do not turn that protection off for DEV HUB,
[run it from source](../README.md#install) instead.

## Check a download

Compare the result with the line in `SHA256SUMS` of the same release:

```powershell
Get-FileHash .\DevHub-0.3.0-setup.exe
```

Releases made while the repository is public also carry a GitHub attestation, which proves that the
file was built from this repository by its own workflow:

```powershell
gh attestation verify .\DevHub-0.3.0-setup.exe --repo Mats324/dev-hub
```

## Options, reviewed in December 2026

A signature shows who published a file and that nobody changed it. It does **not** remove the
SmartScreen warning at once: reputation still has to build up with downloads, and expensive EV
certificates [no longer skip that](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation).

| Option | Cost | For this project |
|---|---|---|
| [SignPath Foundation](https://signpath.org/terms) | free for open source | **Best fit.** Needs a public repository, an automated build and two-factor sign-in. The publisher shown is SignPath Foundation. Acceptance is their decision. |
| [Microsoft Store](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options) | no certificate to buy | The only one with no SmartScreen warning, because Microsoft signs the package. Needs MSIX packaging and a review; an app that starts other programs must be tested there. |
| [Azure Artifact Signing](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options) | about $10 a month | Individual developers only in the USA and Canada. |
| Certificate from an authority | about $150-300 a year | Same reputation to build as the others. Not worth it here. |
| Self-signed certificate | free | Useless for others: Windows does not trust it, and asking people to install it would weaken their security. |

## Plan

1. Make the repository public and publish a release with the current automatic build.
2. Apply to SignPath Foundation and, if accepted, add their signing step to
   `.github/workflows/tests.yml`, before the checksums are computed.
3. Consider the Microsoft Store if the warning remains a real obstacle.
