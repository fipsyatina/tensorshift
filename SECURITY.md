# Security and disclosure

TensorShift targets one trusted local workspace. Keep the API on loopback. Use private Unix-socket databases and separate client and verifier credentials. The demonstration uses synthetic requests. Avoid production data, public listeners and remote providers.

## Reporting a concern

For a public GitHub repository, open **Security → Advisories** and look for **Report a vulnerability**. Use only the private form on the repository you intend to contact. Check that the form identifies that repository before entering details.

**If the private form is missing or unavailable, keep the details offline.** Do not open a public issue, pull request or discussion about the vulnerability. Never post credentials or sensitive reproductions. Availability depends on repository settings. This project makes no guarantee about response times.

In the private form, include the affected revision, impact, minimum synthetic reproduction and expected versus observed behavior. For example, report a duplicate settlement count after a lost response using dummy order TS-101. Remove real IDs, authorization headers, model inputs and outputs, provider bodies and database URLs.

## Containment

Stop affected sends and preserve unresolved holds for reconciliation. Withhold affected artifacts. The credential owner should revoke or rotate exposed secrets promptly, then assess logs, history and copies using [GitHub's sensitive-data guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). Coordinate any history changes separately. Treat backups and runtime environment files as sensitive. See the [recovery guide](docs/runbooks/restore.md).

## Maintainer checks

When the repository becomes public, an administrator must [enable private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository), check access from a signed-in reporter account and verify the monitor’s security alert subscriptions and notification settings. Stop before submitting a report. A visible form alone cannot establish that notifications arrive. Follow [GitHub’s advisory guidance](https://docs.github.com/en/code-security/concepts/vulnerability-reporting-and-management/repository-security-advisories) to coordinate fixes privately.
