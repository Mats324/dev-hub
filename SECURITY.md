# Security policy

## Supported versions

Only the [latest release](https://github.com/Mats324/dev-hub/releases/latest) gets fixes.

## Reporting a vulnerability

Please do not publish the details in an issue. Open the **Security** tab of this repository and
choose **Report a vulnerability**. If that button is not there, open an issue that only asks for a
private contact, without details.

Useful to include: version, Windows or Linux version, steps to reproduce, and what an attacker
would gain. Remove names, paths and addresses you do not want to share. This is a project kept by
one person in spare time: there is no guaranteed response time and no reward.

## What counts as a vulnerability

DEV HUB promises the following. Anything that breaks one of these is a vulnerability:

- No start command runs without the user's approval, and a changed command or script asks again. The
  code a program loads on its own, such as `main.py` in `python main.py`, is outside this promise.
- Importing data never brings approvals with it.
- Scanning only reads project folders.
- The network node listens only on the Tailscale address, answers only approved nodes, and lets no
  node start, stop or change anything on another.
- Nothing about the user leaves the computer, except the version, names and web addresses shared
  with approved nodes. The daily version check asks GitHub for one public address.

The setup is not signed yet: see [docs/SIGNING.md](docs/SIGNING.md) to check a download.
