# Studio 0.5.0 local performance

Run `python tests/studio_benchmark.py` from studio in the existing virtual environment. The opt-in script uses a temporary directory, 12 chapters with 108 prepared sections and long synthetic responses, then adds 100 books, 1,000 chapters, 300 jobs, 3,000 work rows, attempts and history events. The extra load rows measure list rendering. They are synthetic history, not executable jobs.

Five local FastAPI TestClient requests per page, median milliseconds. These times include server processing and template output. They exclude network discovery, browser paint, actual inference and a physical classroom session.

| Page | Median ms | HTML bytes |
| --- | ---: | ---: |
| Dashboard | 28.4 | 18,407 |
| Academic Library | 20.2 | 32,810 |
| Content Factory | 54.4 | 158,157 |
| Factory usage | 92.3 | 82,932 |
| Chapter reader including comparison data | 51.3 | 134,256 |
| Creation wizard | 38.0 | 252,043 |

The first wizard run took 329.7 ms. Grouping chapters by book before rendering removed repeated scans and sorts. The default shelf returns 24 books. Usage and request history show 50 rows per page. Usage still materialises filtered history for totals. The job list still renders all jobs. The chapter view includes linked comparison data and loads figures lazily. No schema or index change was necessary for this load.

The mock course completed 108 drafts in 3.56 seconds of worker time and 2.81 seconds of process CPU. Twenty idle polls averaged 0.78 ms process CPU per poll. Idle waiting is normally three seconds. The benchmark database was 13,320,192 bytes, the workspace 14,041,692 bytes. A separate 100-chapter preparation fixture finished 99 and blocked the scan requiring OCR in 16.67 seconds.

In a separate Windows working-set sample on the 12-chapter mixed PDF fixture, process memory was 85.4 MiB before preparation and 90.3, 90.3, 90.5 and 90.5 MiB after four rounds of 36 steps each, measured after garbage collection. SQLite grew from 671,744 bytes after the first round to 770,048 after the fourth. Repeated work reused prepared pages. This short sample does not establish leak freedom or guarantee release of every native PDF allocation.

## Local request estimates

Read-only comparisons used the same existing chapter and preserved evidence. Conservative, Balanced and Maximum detail each produced seven potential packets totalling 16,701 estimated text tokens and eleven image references. The two targeted continuations separately estimated 2,574 and 2,185 tokens. Omitting empty top-level fields would have changed their prompt components from 1,000 to 997 and 611 to 608. The small difference did not justify changing the working contract. Shipped before and after estimates are equal.

The compiler already compacts JSON, selects subject guidance and relevant terms, deduplicates image names and separates context from primary evidence. Native structured output avoids copying the schema into the instructions. Balanced batching preserves linked ideas and checks input, expected output depth, visual count and byte limits. Estimates use UTF-8 length divided by four. Visual tokens, hidden provider overhead, charging and actual savings are unknown. No long-duration log or stream growth projection was made. Retain audit history pending a reviewed retention policy.
