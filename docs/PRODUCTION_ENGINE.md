# Production engine

The Windows launcher takes the exclusive workspace byte lock before constructing Studio. Run one Uvicorn process through that entry point. The FastAPI lifespan starts one local thread. Idle polling waits three seconds or wakes on an action. No startup service is installed.

1. planning.create orders chapters by book and number. Frozen Plan settings are independent of later UI preference changes. The existing plan_queue.preview can now compile from those settings without saving calls.
2. Worker.claim takes BEGIN IMMEDIATE and checks the singleton lease, priority, turns and wake times. It claims one chapter step. A separate heartbeat extends ownership every 10 seconds for 90 seconds. Each step commits a checkpoint before the next claim.
3. sources uses the existing provider registry and resumable downloader. preparation submits remaining pages to the existing one-thread layout pool. Extraction retains its original per-page transaction and document analysis behaviour. Corrected and reviewed evidence stays protected. Existing prepared tasks skip reconstruction.
4. execution rebuilds eligible packets between sends. dispatch queues exactly one existing plan call and reserves capacity in the same transaction. The direct session rechecks evidence and calls the final grant guard. No SQLite writer spans the AI request.
5. The existing journal, validators and partials chain retain valid sibling sections. Only new compatible first drafts can apply automatically. Candidates replacing reviewed text wait for human review.

The dashboard and history derive from SQLite. Local PDF hashing, planning, SQLite commits and image processing can still cause latency on slow disks. Performance tests use synthetic evidence. No always-on server or remote broker is needed.
