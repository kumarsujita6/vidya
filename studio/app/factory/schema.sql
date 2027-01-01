create table if not exists production_jobs(
 id integer primary key, name text not null, config text not null, fingerprint text not null,
 state text not null, reason text default '', priority integer not null, created integer not null,
 updated integer not null, started integer, finished integer, wake integer default 0,
 failures integer default 0, run_seconds real default 0, turns integer default 0);
create unique index if not exists production_unique on production_jobs(fingerprint)
 where state not in ('Cancelled','Completed','Attention');
create index if not exists production_ready on production_jobs(state,wake,priority);
create table if not exists production_work(
 id integer primary key, job integer not null references production_jobs,
 book integer not null references books, chapter text not null references chapters,
 snapshot text not null, stage text not null, state text not null default 'Pending'
 check(state in ('Pending','Running','Done','Blocked','Ambiguous')),
 reason text default '', retries integer default 0, wake integer default 0,
 result text default '{}', unique(job,chapter));
create index if not exists production_pending on production_work(job,state,wake);
create table if not exists production_grants(
 id integer primary key, job integer not null references production_jobs,
 scope text not null, issued integer not null, expires integer not null, revoked integer,
 cap integer not null check(cap>0));
create unique index if not exists production_active_grant on production_grants(job) where revoked is null;
create table if not exists production_attempts(
 id integer primary key, work integer not null references production_work,
 consent integer not null references production_grants, request integer not null references plan_calls,
 attempt integer unique references plan_attempts, kind text not null, sections text not null,
 state text not null, created integer not null, day text not null, session text not null,
 estimate integer not null, images integer not null, provider_id text default '');
create unique index if not exists production_inflight on production_attempts(request)
 where state in ('Reserved','Dispatching','Ambiguous');
create index if not exists production_day on production_attempts(day,session);
create table if not exists production_events(
 id integer primary key, job integer not null references production_jobs,
 work integer references production_work, execution integer references production_attempts,
 previous text, state text not null, action text not null, reason text not null, created integer not null);
create index if not exists production_history on production_events(job,id);
create table if not exists production_lease(
 id integer primary key check(id=1), owner text not null, work integer references production_work,
 heartbeat integer not null, expires integer not null);
create table if not exists production_backups(
 id integer primary key, name text unique, kind text, created integer, bytes integer, checksum text, verified integer);
create table if not exists production_glossary(
 id integer primary key, book integer references books, en text not null, odia text not null,
 definition text, notes text, source text, reviewed integer default 0, version integer, unique(book,en,version));
create table if not exists production_pairs(
 chapter text references chapters, counterpart text references chapters, alignment text, primary key(chapter,counterpart));
create table if not exists production_changes(
 prior text references chapters, current text references chapters, status text, details text, primary key(prior,current));

