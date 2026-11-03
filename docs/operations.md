# Native-agent operation contract

All JSON inputs below are private workspace files. Never store real form data in source fixtures. Each subcommand has `--help`.

## Establish scope

Use `fmj record --workspace PRIVATE --kind campaign-policy --input policy.json --actor OWNER` to save a confirmed policy matching `schemas/campaign-policy.json`. Confirm titles, locations, exclusions, resource expansion and authority. The owner/operator can use `campaign grant` to delegate routine actions to an agent, bound to a policy ID/version. Actor strings record local delegation; the CLI is not a multi-user authentication server. Restrict host access separately.

After actually testing the selected browser/profile, save private evidence and run `fmj capability --workspace PRIVATE --name browser --evidence PRIVATE/runtime/browser-check.md --adapter ADAPTER`. Test upload and mailbox access separately. Capability evidence hashes detect subsequent changes. They attest the agent's observation; this command does not open a browser.

Inspect workspace defaults with `fmj settings show --workspace PRIVATE`. To change
them without reinitializing the workspace:

```sh
fmj settings set --workspace PRIVATE --timezone Europe/Berlin --language en --actor OWNER
```

Use the configured owner in self-hosted mode or operator in managed mode. Supply
either setting or both. Timezones use IANA names. Changes are recorded in the
private audit history and apply to future scheduling; existing events, submission
times and absolute deadlines retain their original values. Re-running setup
preserves existing settings rather than replacing them.

An interrupted settings change retains its requested before/after values in the
audit log. Inspect `settings show`, then repeat `settings set` to finish or retry;
an uncompleted request alone does not prove that the setting changed.

## Prepare and observe once

`campaign prepare --input intent.json` accepts `opportunity`, `policy_id`, optional document `bundle`, selected `answers`, exact `recipient`, `action`, `attachments`, `form_values` and `purpose`. Actions are `apply`, `send_message`, `connect`, `follow_up`, `submit_proposal`. Complex proposals need substantive human approval. Deduplicate by canonical employer/requisition and contact identity.

A bundle reference has this workspace's `workspace_id`, private `bundle_dir` and final `artifact_hashes` from document finalization. Document-bearing actions must pass current document gates. Document-free messages may omit a CV; actual text and exact recipients still need preflight.

Use `thread_id`, `turn_id` and `reply_to` for each distinct message turn. Applications keep one identity after URL/requisition enrichment or purpose changes. `campaign refresh --operation ID --input changes.json` retains the previous unsent revision; submitted/uncertain sends cannot be refreshed. Selected answers require `question_context`: field to exact `question`, `scope` and `answer_id`. Actual form context and values must match.

Build with `--workspace` and the complete `--profile`. Production checks require complete current field dependencies. Select the exact approved `standard.pdf` or `inactive.pdf` with attachment `role: cv`, path and hash. Supporting originals keep separate roles. Upload capability needs its own observed check. See [tracking](tracking.md) for registries, referral waits, observations and recovery.

Immediately before sending, observe actual `fields`, `recipient`, `cc`, `bcc`, `attachments`, attachment `constraints` and `validation_errors`. For replies with quoted history, record `quoted_history` and `new_text_position: "above_quote"`. They must match prepared intent. Recheck real tool permissions: a ticket does not override a tool-required handoff.

Call `campaign begin --operation ID --input actual-form.json --actor AGENT`. On success it returns a ticket and exact intent. Perform that one native action, then `campaign complete --operation ID --input outcome.json`; its input has `ticket`, `outcome` and observed `evidence`. Outcomes are `submission_observed`, `not_sent` or `delivery_unknown`. Never infer success from a timeout or absence of an error.

The ticket is consumed once, including an uncertain outcome. A new `begin` cannot overlap an in-flight/unknown operation. After a crash use `campaign recover`, inspect browser/mail evidence and `campaign reconcile`; never resend first. Missing matching email acknowledgement is distinct from observed delivery. `campaign receipt` records a matched acknowledgement.

## When the candidate submits an application

Keep a prepared operation for the exact vacancy, using `campaign prepare` as
usual. A human can upload the reviewed files and submit the form when the selected
browser integration cannot perform those steps. Do not call `campaign begin` or
`complete` to manufacture an agent send for that handoff.

If the candidate confirms submission before an employer acknowledgement arrives,
save private JSON such as:

```json
{
  "submitted_at": "2026-11-03T14:30:00+01:00",
  "confirmed_by": "owner",
  "evidence": "Candidate confirmed submitting this vacancy through the employer portal."
}
```

Replace the time with the actual submission time, including its UTC offset, and
`confirmed_by` with the configured candidate/owner identity. Reference the actual
confirmation or private evidence; never invent it. Record it as the configured
owner in self-hosted mode or operator in managed mode:

```sh
fmj campaign record-submission --workspace PRIVATE --operation ID --input manual.json --actor OWNER
```

This records the submission once, without adding an agent attempt or claiming an
employer acknowledgement. Submitted attachments and route remain unverified;
the prepared attachment list is not proof of what the person uploaded. Previous
failed agent attempts retain their outcomes. An actual submission before the
operation was prepared is imported history, not a new campaign send. In-flight
or uncertain delivery must be resolved before using this command.

When an exact employer acknowledgement is available, use `campaign receipt`
directly, even if no agent dispatched anything, or attach it later to the manual
record. Example private receipt JSON:

```json
{
  "employer": "Synthetic Laboratory",
  "url": "https://example.invalid/jobs/one",
  "message_id": "synthetic-acknowledgement-001",
  "submitted_at": "2026-11-03T14:30:00+01:00",
  "evidence": "Private reference to the exact employer acknowledgement."
}
```

```sh
fmj campaign receipt --workspace PRIVATE --operation ID --input receipt.json --actor OWNER
```

Use the real employer, requisition ID or canonical vacancy URL and stable
message/receipt identifier. Preserve the actual submission time when known;
do not substitute the import time. Without a known time, receipt-only recovery
is historical. General company mail is not an application acknowledgement.
Repeated confirmations or receipts never create a second application.

## Pauses and handoffs

Every actor owns its pause. Client resume cannot clear an operator pause. Unknown deliveries and concrete credential/agreement/answer blockers remain. Save the canonical URL, completed steps, attachments and exact missing action before closing a blocked form. Close inactive task-created tabs and preserve user tabs.

Final offer, terms, appointment, withdrawal and paid decisions require the responsible person. Interview invitations trigger preparation and draft responses. A new fact or rule governs future work without rewriting historical submitted snapshots.
