# Level 1 Submission Checklist

## Documentation and declaration

- [x] README reflects the verified local Docker run and current saved evaluation.
- [x] Design summary is concise and targets the four-page maximum; confirm pagination in the submission template.
- [x] AI and third-party usage declaration lists model ID, configuration, token/request counts, tool calls, and services used.
- [x] Synthetic data, root-cause limitations, Gemini failures, and unverified external SwiftShip integration are disclosed.
- [x] Test report distinguishes live local Docker behavior from saved Gemini/hybrid evaluation results.

## Evidence and reproducibility

- [x] Frozen evaluation reports remain in `evaluation/reports/`; comparison cites engine `a69542e`.
- [x] Investigation `inv-c213ffae` has accessible investigation, event, evidence, and diagnosis endpoints.
- [x] Its two supporting evidence citations resolve to returned evidence; trace scan found no common credential-pattern matches.
- [x] Docker startup/shutdown commands and loopback port behavior are documented in `QUICKSTART.md`.
- [ ] Before submission, render the design document with the official template and confirm it is at most four pages.
- [ ] Add any submission-required screenshots or demo links only after capturing them from the final application; do not use fabricated or stale screenshots.

## Final safety review

- [x] `.env` remains git-ignored; do not attach it or paste credential values into the submission.
- [x] No evaluation scoring or frozen engine code was changed for this documentation update.
- [x] No external SwiftShip/FedEx/IITM production integration is claimed.
- [ ] Check the submission portal's file format, naming, and team declaration requirements before upload.
