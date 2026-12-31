create table if not exists books(
 id integer primary key, title text, curriculum text, grade integer, subject text, language text,
 year text, edition text, publisher text, reference text, url text, licence text, notes text,
 linked integer references books, alignment text
);
create table if not exists chapters(
 id text primary key, book integer references books, number integer, en text, odia text,
 approved integer default 0, revision integer default 0
);
create table if not exists sections(
 id integer primary key, chapter text references chapters, name text, unique(chapter,name)
);
create table if not exists documents(
 id integer primary key, book integer references books, name text, digest text unique, pages integer
);
create table if not exists pages(
 id integer primary key, doc integer references documents, num integer, printed text default '',
 relative integer, chapter text references chapters, raw text default '', corrected text,
 state text default 'Pending', reviewed integer default 0, evidence text default '[]',
 image text, unique(doc,num)
);
create table if not exists items(
 id integer primary key, page integer references pages, seq integer, kind text, original text,
 corrected text, box text, font text, confidence text, image text, status text default 'Pending',
 notes text default '', section integer references sections, linked integer references items,
 merged integer references items, revision integer default 1
);
create index if not exists item_page on items(page,seq);
create view if not exists inventory as
 select i.*,p.doc,p.num,p.printed,p.relative,p.chapter,p.reviewed,d.book from items i
 join pages p on p.id=i.page join documents d on d.id=p.doc where i.merged is null;
create table if not exists terms(
 id integer primary key, en text, odia text, meaning text, subject text, grade integer, reference text, status text
);
create table if not exists tasks(
 id integer primary key, chapter text references chapters, sources text, prompt text default '',
 manifest text, snapshot text, provider text, status text default 'Pending', error text default '',
 rejected text, academic integer default 0, translated integer default 0, stale integer default 0,
 archived integer default 0, version integer default 0
);
create table if not exists drafts(
 id integer primary key, task integer references tasks, version integer, response text,
 manifest text, prompt text, snapshot text, created text default current_timestamp, unique(task,version)
);
create table if not exists exports(
 id integer primary key, chapter text references chapters, revision integer, mode text,
 filename text unique, bytes integer, created text default current_timestamp
);
create table if not exists events(
 id integer primary key, action text, ref text, evidence text, created text default current_timestamp
);
