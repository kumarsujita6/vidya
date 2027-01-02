# Production states

The authoritative transition tables live in studio/app/factory/state.py. Control routes check the recorded state inside a write transaction.

| From | Action or observation | Result |
| --- | --- | --- |
| Draft | Explicitly confirm the preview | Queued or Scheduled |
| Queued or Scheduled | Claim eligible step | Running |
| Running | Successful step | Queued, Scheduled or Completed |
| Running | Pause or cancel | Pausing or Cancelling until checkpoint |
| Waiting | Teacher resolves cause and resumes | Queued |
| Running | No eligible chapters remain and any are blocked or ambiguous | Attention |
| Completed or Cancelled | New scope | Create another plan |

Waiting includes Paused, Authentication, Network, Provider and Quota. The chapter chain is Acquire → Extract → Prepare → Plan → Generate → optional Translate → Validate → Review. A preparation job ends after preparation. Local validation and export can enter at their respective steps.

Work states are Pending, Running, Done, Blocked and Ambiguous. A blocked chapter can be retried individually. An ambiguous send requires owner reconciliation and fresh consent. Completed means the requested operation finished. Only the existing teacher controls confer academic approval. Studio does not publish.
