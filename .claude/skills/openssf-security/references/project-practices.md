# OpenSSF Concise Guide for Developing More Secure Software

Condensed from the OpenSSF Best Practices Working Group guide, version 2023-06-14 with
later additions. Full text:
<https://best.openssf.org/Concise-Guide-for-Developing-More-Secure-Software>

The numbering follows the original guide. Tools named are examples, not requirements.

## People and process

1. All privileged developers (commit or merge rights) use multi-factor authentication.
2. Learn secure development. The OpenSSF offers a free course:
   <https://openssf.org/training/courses/>
10. Review before accepting changes. Enforce it with protected branches or rulesets.
11. Document how to report vulnerabilities and prepare for them. Publish a security
    policy (`SECURITY.md`) with contacts. Use the OSS vulnerability guide:
    <https://github.com/ossf/oss-vulnerability-guide>
16. Notify the community of vulnerabilities in your project. Publish advisories with
    affected versions, mitigations, and fixed versions. Get a CVE ID.
23. Consider a third-party security review or audit.
24. Continuously improve.
25. Manage succession: clear governance and more than one trustworthy maintainer.

## Dependencies

4. Evaluate software before selecting it as a direct dependency. Add it only if needed,
   double-check the name against typosquatting, and fetch it from the correct registry.
   See <https://best.openssf.org/Concise-Guide-for-Evaluating-Open-Source-Software>
5. Use package managers (system, language, container) so updates are fast.
7. Monitor known vulnerabilities in direct and indirect dependencies (Dependabot, GitLab
   dependency scanning, `pip-audit`, `osv-scanner`). Update vulnerable ones quickly.
8. Keep dependencies reasonably up to date after a cooldown of about 3 days for releases
   without known vulnerabilities. Cooldowns counter most malicious package releases.
   See <https://cooldowns.dev/>
18. Publish and consume a software bill of materials (SBOM): SPDX or CycloneDX.

## Code and tests

3. Use a combination of tools in CI to detect vulnerabilities (linters, SAST, secret
   scanners, dependency scanners). See
   <https://github.com/ossf/wg-security-tooling/blob/main/guide.md>
6. Implement automated tests, including negative tests, thorough enough to ship when
   they pass.
9. Do not push secrets to a repository. Use tools that detect pushed secrets.
21. Implement OWASP ASVS and follow the relevant OWASP cheat sheets.
22. Apply SAFECode's Fundamental Practices for Secure Software Development.
26. Prefer memory-safe languages. Python qualifies; keep that property when calling into
    C extensions.
29. Apply focused OpenSSF guides, such as:
    - Secure Coding Guide for Python: <https://github.com/ossf/python-secure-coding-guide>
    - Correctly Using Regular Expressions for Secure Input Validation:
      <https://best.openssf.org/Correctly-Using-Regular-Expressions>
    - Compiler Options Hardening Guide for C and C++ (only if building native code).

## Build, release, and distribution

12. Make it easy for users to update: stable APIs, semantic versioning, a deprecation
    process.
13. Sign important releases with standard tools (Sigstore `cosign`).
14. Earn an OpenSSF Best Practices badge: <https://www.bestpractices.dev/>
15. Improve the OpenSSF Scorecard score for open source projects on GitHub:
    <https://github.com/ossf/scorecard>
17. Improve the SLSA level of the build and distribution process: <https://slsa.dev/>
19. Onboard into LFX Security if the project belongs to the Linux Foundation.
20. Apply the CNCF Software Supply Chain Best Practices guide.
27. A released source package contains only content from version control; generated
    files are rebuilt by the recipient (lesson from the xz utils attack, CVE-2024-3094).
28. Production websites load assets only from domains you control (lesson from the
    polyfill.io attack, 2024).

## Applying this to a small Python tool like this repo

Start with the items that cost little and close the common doors:

- Secrets only in `.env` (gitignored) or the environment, with `.env.example` holding
  placeholders. Add a secret scanner (`gitleaks` or GitHub secret scanning).
- Pin dependencies (`pyproject.toml` declares them, `uv.lock` pins them) and run `pip-audit`
  or Dependabot. Wait a few days before adopting a fresh release.
- In every workflow, pin each action to a full commit hash with the version in a
  trailing comment, and give the token the minimum permission: `permissions: {}` at
  the workflow level and an explicit map per job (see the workflow section of
  `SKILL.md`). Scorecard checks both (`Pinned-Dependencies`, `Token-Permissions`).
- Add `SECURITY.md` with a reporting contact.
- Protect `main` and require review.
- Tests cover the parsers with hostile input (log injection, odd encodings, huge
  payloads), not only the happy path. `tests/` starts that: the RSS parser refusing a
  DOCTYPE, the .env quoting rules, the message escaping.
