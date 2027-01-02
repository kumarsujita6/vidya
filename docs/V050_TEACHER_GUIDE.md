# Preparing your first textbook

**Already have part of a lesson?** Start with [the one-request pilot](V050_LIVE_PILOT_GUIDE.md) to continue the saved attempt and preserve completed teaching.

## Start safely

1. Double-click `studio/start_studio.bat`. Leave Studio open while working. Use [Content Factory](http://127.0.0.1:8765/factory).
2. Choose **Backups → Workspace → Back up now** to save the database, PDFs, images and academic files privately. Choose **Verify backup** and keep the folder private. A database-only copy omits source PDFs and images. [Separate-copy restore](PRODUCTION_BACKUPS.md) requires Studio to be closed.
3. Register the edition using the cached catalogue or **Textbook Acquisition**. For local folders, import the PDFs, check the chapter names and assign page ranges. Check rights before using an external service.

## Make the first job small

1. In **AI Workspace** select Direct ChatGPT, check the intended account and use **Refresh available models**. If Astra is absent, stop and resolve access. There is no automatic model switch.
2. Choose **Create production job**. Check curriculum, class, subject, medium and edition. Expand the textbook, choose **Clear selection** and select one chapter. For a single section, select that chapter and choose its section. Choose an unfinished, rights-cleared section with verified evidence.
3. Keep **Lesson**, **Textbook Master**, **Classroom**, **English**, **original**, **native**, low reasoning and Balanced batching. Leave optional additions off. Choose **Cautious** to allow at most one request. Leave unattended restart off.
4. Choose **Preview production plan**. Check the edition, proposed material, images and warnings. If a PDF is missing, use a local **Prepare** job first. Review the PDF and preview again after acquisition.
5. Confirm only if you have permission to send the listed material. Select **Start production**. For a future job choose the start time before preview. Saving a draft sends nothing.
6. Follow the chapter table. Check **Usage** for recorded requests and reported tokens. A local limit tells you nothing about the remaining ChatGPT subscription.

## Run a book

Open [Create production job](http://127.0.0.1:8765/factory/new). Expand the correct book and choose **Select entire book**. Check the chapter count. Choose **Next · Teaching style**, then **Prepare**. Continue through Automation, preview the plan, check download rights and confirm local processing. This can fetch official PDFs and prepare pages without an AI request.

Open the completed job. Resolve missing pages, assignment or OCR problems and inspect the evidence. Create a fresh **Lesson** job for **Select unfinished chapters** or **Select missing chapters**. Check partial drafts separately before sending an alternative. Use **Balanced** or lower its limits. Check both the daily and session limits. Enable scheduled resumption or keep-awake only if wanted. Keep the laptop powered and Studio open. Review every entry in the plan. Check the account, schedule, expiry, permitted continuations and repairs. Use **Go back and edit** for changes. Give one explicit confirmation for the listed work only.

**Pause** waits for the current step. **Resume** continues an eligible job. **Cancel** or **Revoke authorisation** prevents another send. A request already sent may still use quota. After shutdown, start Studio again, check the job and refresh available models when asked. An expired grant needs another preview.

## Resolve exceptions

- For missing text, unclear pictures or a scan, open **Issues**, then PDF Inspector or Content Inventory. Check the actual page. Correct evidence and re-plan changed work. Retry a blocked chapter when its cause is resolved.
- For an interrupted request use **Generated Content → Recover available content** first. Check official usage before reconciling an uncertain request in AI Workspace. Never resend simply because the page closed.
- For a provider limit with no confirmed retry time, wait until access is available. For a local job cap, preview only remaining work under a new budget.
- For the existing Curiosity pilot inspect Lesson 18 Section 2 and Lesson 11 Attempt 3 Sections 3 and 4. Compare the unresolved explanations with the page before considering a continuation. Preserve the existing material.

## Read, translate and export

Open [Academic Library](http://127.0.0.1:8765/library), find the edition, select **Open book** and expand a chapter. **Read lesson** shows applied versions and language checks. **Continuous reader** opens generated material, including partial passages. Use **Compare textbook** to inspect original evidence. Select a passage to find its source or choose an original page. Use **Contents**, search, **Focus**, **Teach full screen** and **Hide answers** during class. The same browser remembers your place. Choose **Bilingual** for available paired text.

Check English accuracy and completeness in Review Centre. Apply a compatible proposal and approve academic review only after reading it. Choose **Translate** to create private Odia candidates, or **English then Odia** to plan both stages together. In the latter case, review English and retry the waiting chapter. Compare meaning, technical terms, numbers, diagrams and formulae. Apply only compatible proposals and review the resulting revision in both languages. Check **Read lesson** for alignment and missing terms. Confirm **Approve translation review** only after checking meaning against both editions.

Check all source items, page reviews, titles, permissions, academic accuracy and translation. Approve the chapter explicitly in Coverage Reports. **Export** prepares a private draft where supported, or approved output when all gates pass. Use only the individual chapter JSON with the Android reader. The file must fit within 2 MiB. Figure references and plain expressions do not include the local images or advanced typesetting. Do not distribute restricted evidence.
