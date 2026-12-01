#!/usr/bin/env python3
import datetime as dt
import os
import pathlib
import re
import shutil
import subprocess
import sys
from collections import defaultdict

PKG = pathlib.Path(__file__).resolve().parent.parent
WIKI = pathlib.Path(os.environ.get("WIKI_HOME") or (pathlib.Path.home() / ".agents" / "wiki"))
TODAY = dt.date.today()
STALE_DAYS = int(os.environ.get("WIKI_STALE_DAYS", "180"))
ARCHIVE_DAYS = int(os.environ.get("WIKI_ARCHIVE_DAYS", "90"))
LESSONS_MAX = int(os.environ.get("WIKI_LESSONS_MAX", "12"))
DUP_JACCARD = int(os.environ.get("WIKI_DUP_JACCARD", "55"))
DUP_MIN_PAGES = int(os.environ.get("WIKI_DUP_MIN_PAGES", "8"))
REPORTS_KEEP = int(os.environ.get("WIKI_REPORTS_KEEP", "30"))
STALE_FACT_DAYS = int(os.environ.get("WIKI_FACT_STALE_DAYS", "90"))
STALE_PROMOTED_DAYS = int(os.environ.get("WIKI_PROMOTED_STALE_DAYS", "90"))


def outpath(path):
    return pathlib.Path(path).as_posix()


def die(message, code=1):
    print(message, file=sys.stderr)
    raise SystemExit(code)


def pages():
    result = []
    for base in ("solutions", "facts"):
        root = WIKI / base
        if root.is_dir():
            result.extend(p for p in root.rglob("*.md") if p.name != "README.md")
    return sorted(result, key=lambda p: outpath(p.relative_to(WIKI)))


def rel(path):
    try:
        return outpath(path.relative_to(WIKI))
    except ValueError:
        return outpath(path.resolve().relative_to(WIKI.resolve()))


def frontmatter(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], ""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return [], text
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            return lines[1:end], "\n".join(lines[end + 1:])
    return lines[1:], ""


def field(path, key):
    for line in frontmatter(path)[0]:
        if line.startswith(key + ":"):
            value = line[len(key) + 1:].lstrip()
            if key != "title":
                value = value.split("#", 1)[0].rstrip()
            return value
    return ""


def split_inline(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    items, current, quote = [], "", ""
    for char in raw:
        if quote:
            if char == quote:
                quote = ""
            else:
                current += char
        elif char in "\"'":
            quote = char
        elif char == ",":
            if current.strip():
                items.append(current.strip())
            current = ""
        else:
            current += char
    if current.strip():
        items.append(current.strip())
    return items


def field_list(path, key):
    return split_inline(field(path, key))


def kind(path):
    explicit = field(path, "kind")
    if explicit:
        return explicit
    try:
        under = path.relative_to(WIKI).parts
    except ValueError:
        under = ()
    if under and under[0] == "facts":
        return "fact"
    if under and under[0] == ".raw":
        return "raw"
    return "solution"


def status_ok(page_kind, status):
    if page_kind == "fact":
        return status in {"verified", "open", "obsolete", "conflict"}
    if page_kind == "solution":
        return status in {"verified", "workaround", "unconfirmed", "active", "obsolete", "conflict"}
    return True


def node_paths(ref, source=None):
    if not ref:
        return []
    candidate = pathlib.Path(ref)
    if candidate.is_absolute():
        return [candidate] if candidate.is_file() else []
    if source:
        local = source.parent / candidate
        if local.is_file():
            return [local.resolve()]
    rooted = WIKI / candidate
    if rooted.is_file():
        return [rooted.resolve()]
    wanted = pathlib.Path(ref).name
    if not wanted.endswith(".md"):
        wanted += ".md"
    return [p.resolve() for p in pages() if p.name == wanted]


def node_label(path):
    return path.stem


def day_epoch(value):
    return dt.datetime.combine(dt.date.fromisoformat(value), dt.time(), dt.timezone.utc).timestamp()


def age_days(value):
    return (TODAY - dt.date.fromisoformat(value)).days


def body_links(text):
    code = re.compile(r"`+[^`\n]*`+|```.*?```|~~~.*?~~~", re.S)
    link = re.compile(r"\[\[([^\[\]\n]+)\]\]")
    return link.findall(code.sub("", text))


def resolves(target, source):
    if target.startswith("/"):
        return pathlib.Path(target).is_file()
    if (source.parent / target).is_file() or (WIKI / target).is_file():
        return True
    stem = pathlib.Path(target).stem if "/" in target or target.endswith(".md") else target
    return any(p.stem == stem for p in pages())


def check_links(mode):
    bad = False
    for path in pages():
        _, body = frontmatter(path)
        for raw in sorted(set(body_links(body))):
            target = raw.split("|", 1)[0].strip()
            if not target:
                continue
            if not resolves(target, path):
                print(f"{'err  ' if mode == 'verify' else ''}dead wikilink ({target}): {rel(path)}")
                bad = True
            elif mode == "lint" and ("/" in target or target.endswith(".md")):
                print(f"advisory: path wikilink ({target}): {rel(path)}")
    return bad


def cmd_find(args):
    include_all = bool(args and args[0] == "--all")
    if include_all:
        args = args[1:]
    if not args:
        die("usage: wiki find [--all] <terms>")
    query = " ".join(args)
    regex = os.environ.get("WIKI_REGEX", "0") == "1"
    try:
        pattern = re.compile(query if regex else re.escape(query), re.I)
    except re.error as exc:
        print(f"search error (rg exit 2) for: {query}", file=sys.stderr)
        return 2
    hits = []
    for path in pages():
        text = path.read_text(encoding="utf-8", errors="replace")
        if pattern.search(text) or (" " not in query and query.casefold() in path.stem.casefold()):
            hits.append(path)
        elif " " not in query:
            for alias in field_list(path, "aliases"):
                if query.casefold() in alias.casefold():
                    hits.append(path)
                    break
    if not hits:
        print(f"no match for: {query}\ntry a shorter fragment, or: wiki list")
        return 0
    obsolete = [p for p in hits if field(p, "status") == "obsolete"]
    visible = hits if include_all else [p for p in hits if field(p, "status") != "obsolete"]
    if not visible:
        print(f"no active match for: {query} ({len(obsolete)} obsolete hidden; re-run with --all)")
        return 0
    for path in visible:
        print(f"--- {rel(path)}  [{kind(path)} · {field(path, 'status')}, recurrence {field(path, 'recurrence')}]")
        one = field(path, "oneliner")
        if one:
            print(f"    = {one}")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        shown = 0
        for number, line in enumerate(lines, 1):
            if line.startswith("oneliner:") or not pattern.search(line):
                continue
            print(f"    {outpath(path)}:{number}:{line}")
            shown += 1
            if shown == 4:
                break
    if obsolete and not include_all:
        print(f"(... {len(obsolete)} obsolete match(es) hidden; re-run with --all to include)")
    return 0


def cmd_show(args):
    if len(args) != 1:
        die("usage: wiki show <slug|relative-path>")
    matches = node_paths(args[0])
    if not matches:
        print(f"not found: {args[0]}")
        return 1
    if len(matches) > 1:
        print(f"ambiguous ({len(matches)} matches), use a path:")
        for match in matches:
            print(f"  {rel(match)}")
        return 2
    path = matches[0]
    page_kind, status = kind(path), field(path, "status")
    one = field(path, "oneliner") or field(path, "title")
    print(f"{node_label(path)}  [{page_kind}{' · ' + field(path, 'maturity') if field(path, 'maturity') else ''}  {status or 'NO-STATUS'}]")
    if one:
        print(f"  = {one}")
    valid_from, valid_to = field(path, "valid_from"), field(path, "valid_to")
    if valid_from or valid_to:
        print(f"  valid {valid_from or '?'} -> {valid_to or 'now'}")
    verified = field(path, "verified_at") or field(path, "last_verified")
    if verified:
        sys.stdout.write(f"  verified {verified}")
    expires, recurrence = field(path, "expires"), field(path, "recurrence")
    if expires and expires != "null":
        sys.stdout.write(f"   expires {expires}")
    if recurrence:
        sys.stdout.write(f"   recurrence {recurrence}")
    print()
    for key in ("supersedes", "contradicts", "related"):
        refs = field_list(path, key)
        if refs:
            print(f"  {key}:")
            for ref in refs:
                print(f"    -> {ref.replace(chr(92), '/')}")
    inbound = []
    for other in pages():
        if other == path:
            continue
        if node_label(path) in field_list(other, "supersedes") + field_list(other, "contradicts"):
            inbound.append(other)
    if inbound:
        print("  superseded/contradicted by:")
        for other in inbound:
            print(f"    <- {node_label(other)}")
    current, hops, visited = path, 0, {path}
    while hops < 10:
        successor = next((p for p in pages() if node_label(current) in field_list(p, "supersedes")), None)
        if successor is None or successor in visited:
            break
        current, hops = successor, hops + 1
        visited.add(current)
        print(f"  -> chain {hops}: {node_label(current)} [{field(current, 'status')}]")
    if hops:
        print(f"  (current endpoint: {node_label(current)})")
    return 0


def cmd_list():
    for path in pages():
        parts = path.relative_to(WIKI).parts
        if parts[0] == "solutions":
            print(outpath(path.relative_to(WIKI / "solutions").with_suffix("")))
        elif parts[0] == "facts":
            print(f"fact:{path.stem}")
    return 0


def cmd_stale():
    count = 0
    for path in pages():
        status = field(path, "status")
        if status == "obsolete":
            continue
        if status == "conflict":
            print(f"conflict  {rel(path)}")
            count += 1
            continue
        page_kind = kind(path)
        expires = field(path, "expires")
        if expires and expires != "null":
            try:
                expired = dt.date.fromisoformat(expires) <= TODAY
            except ValueError:
                expired = False
            if expired:
                print(f"expired   {rel(path)}  [{page_kind}, expires {expires}]")
                count += 1
                continue
        seen = field(path, "verified_at") or field(path, "last_verified") or field(path, "last_seen")
        if not seen:
            continue
        try:
            age = age_days(seen)
        except ValueError:
            continue
        limit = STALE_DAYS
        if page_kind == "fact":
            limit = STALE_PROMOTED_DAYS if field(path, "maturity") == "promoted" else STALE_FACT_DAYS
        if age >= limit:
            print(f"stale     {rel(path)}  [{page_kind}, {age}d > {limit}d]")
            count += 1
    if not count:
        print("nothing stale")
    return 0


def cmd_verify(args):
    mode = args[0] if args else ""
    bad, count = False, 0
    for path in pages():
        count += 1
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not lines or lines[0] != "---":
            print(f"err  no frontmatter: {rel(path)}")
            bad = True
            continue
        fences = [i for i, line in enumerate(lines) if re.fullmatch(r"---\s*", line)]
        if len(fences) < 2:
            print(f"err  unterminated frontmatter: {rel(path)}")
            bad = True
            continue
        page_kind = kind(path)
        declared, stem = field(path, "slug"), path.stem
        if declared and declared != stem:
            print(f"err  slug mismatch ({declared} != {stem}): {rel(path)}")
            bad = True
        status = field(path, "status")
        if status and not status_ok(page_kind, status):
            print(f"err  bad status for {page_kind} ({status}): {rel(path)}")
            bad = True
        for key in ("valid_from", "valid_to", "recorded_at", "verified_at", "expires", "first_seen", "last_seen", "obsolete_since"):
            value = field(path, key)
            if not value or value == "null":
                continue
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                print(f"err  date not YYYY-MM-DD {key}={value}: {rel(path)}")
                bad = True
            else:
                try:
                    dt.date.fromisoformat(value)
                except ValueError:
                    print(f"err  bad date {key}={value}: {rel(path)}")
                    bad = True
        for key in ("supersedes", "contradicts", "related"):
            for target in field_list(path, key):
                if not node_paths(target, path):
                    print(f"err  {key} edge does not resolve ({target}): {rel(path)}")
                    bad = True
    bad = check_links("verify") or bad
    if not bad:
        print(f"verify ok: {count} pages ({mode or 'schema'})")
        return 0
    print("verify FAILED")
    return 1


def cmd_lint():
    bad, advisory = False, False
    now = TODAY
    for path in pages():
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not lines or lines[0] != "---":
            print(f"err  no frontmatter: {rel(path)}")
            bad = True
            continue
        fences = [i for i, line in enumerate(lines) if re.fullmatch(r"---\s*", line)]
        if len(fences) < 2:
            print(f"err  unterminated frontmatter: {rel(path)}")
            bad = True
            continue
        for key in ("valid_from", "valid_to", "recorded_at", "verified_at", "expires", "first_seen", "last_seen", "obsolete_since"):
            value = field(path, key)
            if not value or value == "null":
                continue
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ValueError
                dt.date.fromisoformat(value)
            except ValueError:
                print(f"err  date not YYYY-MM-DD {key}={value}: {rel(path)}")
                bad = True
        declared, stem = field(path, "slug"), path.stem
        if declared and declared != stem:
            print(f"slug mismatch ({declared} != {stem}): {rel(path)}")
            bad = True
        title = field(path, "title") or field(path, "slug")
        status, page_kind = field(path, "status"), kind(path)
        seen = field(path, "last_verified") or field(path, "last_seen")
        recurrence = field(path, "recurrence")
        if not title:
            print(f"missing title: {rel(path)}")
            bad = True
        if not status:
            print(f"missing status: {rel(path)}")
            bad = True
        elif not status_ok(page_kind, status):
            print(f"bad status for {page_kind} ({status}): {rel(path)}")
            bad = True
        if page_kind == "fact":
            _, body = frontmatter(path)
            chars = len(re.sub(r"\s", "", body))
            if chars < 200:
                print(f"thin fact body ({chars} chars < 200): {rel(path)}")
                bad = True
            if field(path, "title") == field(path, "oneliner"):
                print(f"advisory: title repeats oneliner: {rel(path)}")
        for key in ("supersedes", "contradicts", "related"):
            for target in field_list(path, key):
                if not node_paths(target, path):
                    print(f"dead {key} edge ({target}): {rel(path)}")
                    bad = True
        if not recurrence:
            print(f"missing recurrence: {rel(path)}")
            bad = True
        elif not recurrence.isdigit():
            print(f"bad recurrence ({recurrence}): {rel(path)}")
            bad = True
        elif int(recurrence) >= 2:
            print(f"promote to LESSONS.md ({recurrence} days): {rel(path)}")
            advisory = True
        limit = STALE_DAYS
        if page_kind == "fact":
            limit = STALE_PROMOTED_DAYS if field(path, "maturity") == "promoted" else STALE_FACT_DAYS
        if seen and status != "obsolete":
            try:
                age = (now - dt.date.fromisoformat(seen)).days
            except ValueError:
                age = -1
            if age >= limit:
                print(f"stale ({age} days > {limit}, {status}): {rel(path)}")
    bad = check_links("lint") or bad
    aliases = defaultdict(list)
    for path in pages():
        for alias in field_list(path, "aliases"):
            aliases[alias.casefold()].append(rel(path))
    for alias, paths in sorted(aliases.items()):
        unique = sorted(set(paths))
        if len(unique) > 1:
            print(f"shared alias ({alias}): {', '.join(unique)}")
            bad = True
    if not bad and not advisory:
        print("lint clean")
    return 1 if bad else 0


def cmd_index(silent=False):
    is_clone = (WIKI / "SKILL.md").is_file() and (WIKI / "scripts").is_dir()
    index = WIKI / ("INDEX.md" if is_clone else "README.md")
    if not index.exists():
        index.write_text("# Index\n" if is_clone else f"# {WIKI.name}\n", encoding="utf-8")
    text = index.read_text(encoding="utf-8", errors="replace")
    if "<!-- index:start -->" not in text:
        if is_clone:
            text = "# Index\n\n<!-- index:start -->\n<!-- index:end -->\n"
        else:
            text += "\n## Index\n\n<!-- index:start -->\n<!-- index:end -->\n"
    active = [p for p in pages() if field(p, "status") != "obsolete"]
    obsolete = [p for p in pages() if field(p, "status") == "obsolete"]
    sections = ["### Where to start", ""]
    domains = defaultdict(list)
    for path in active:
        parts = path.relative_to(WIKI).parts
        domain = parts[1] if len(parts) >= 3 else parts[0]
        domains[domain].append((path.stem, rel(path)))
    for domain in sorted(domains):
        entries = domains[domain]
        links = ", ".join(f"[{slug}]({path})" for slug, path in entries)
        sections.append(f"- **{domain}** ({len(entries)}): {links}")
    sections.extend(["", "### Active pages", "", "| Page | Domain | Status | Last seen |", "| --- | --- | --- | --- |"])
    for path in active:
        sections.append(f"| [{field(path, 'title')}]({rel(path)}) | {path.parent.name} | {field(path, 'status')} | {field(path, 'last_seen')} |")
    if obsolete:
        sections.extend(["", f"### Obsolete / historical ({len(obsolete)})", "", f"<details><summary>{len(obsolete)} obsolete pages</summary>", "", "| Page | Domain | Status | Last seen |", "| --- | --- | --- | --- |"])
        for path in obsolete:
            sections.append(f"| [{field(path, 'title')}]({rel(path)}) | {path.parent.name} | {field(path, 'status')} | {field(path, 'last_seen')} |")
        sections.extend(["", "</details>"])
    generated = "\n".join(sections)
    start, end = "<!-- index:start -->", "<!-- index:end -->"
    before, rest = text.split(start, 1)
    suffix = rest.split(end, 1)[1]
    index.write_text(before + start + "\n\n" + generated + "\n" + end + suffix, encoding="utf-8")
    if not silent:
        print(f"indexed {len(pages())} entries")
    return 0


def cmd_new(args):
    if len(args) != 2:
        die("usage: wiki new <domain> <slug>  |  wiki new fact <slug>")
    domain, slug = args
    if domain == "fact":
        directory = WIKI / "facts"
        target = directory / f"{slug}.md"
        if target.exists():
            die(f"exists: {outpath(target)}")
        directory.mkdir(parents=True, exist_ok=True)
        content = (PKG / "assets/templates/fact.md").read_text(encoding="utf-8")
        for key in ("slug", "valid_from", "recorded_at", "verified_at", "last_seen"):
            value = slug if key == "slug" else TODAY.isoformat()
            content = re.sub(rf"(?m)^{key}:.*$", f"{key}: {value}", content)
        target.write_text(content, encoding="utf-8")
    else:
        directory = WIKI / "solutions" / domain
        target = directory / f"{slug}.md"
        if target.exists():
            die(f"exists: {outpath(target)}")
        directory.mkdir(parents=True, exist_ok=True)
        content = (WIKI / "templates/entry.md").read_text(encoding="utf-8")
        title = slug.replace("-", " ")
        title = title[:1].upper() + title[1:]
        for key, value in (("title", title), ("first_seen", TODAY.isoformat()), ("last_seen", TODAY.isoformat()), ("last_verified", TODAY.isoformat())):
            content = re.sub(rf"(?m)^{key}:.*$", f"{key}: {value}", content)
        target.write_text(content, encoding="utf-8")
        cmd_index()
    print(outpath(target))
    return 0


def cmd_mv(args):
    if len(args) != 2:
        die("usage: wiki mv <old-slug-or-path> <new-rel-path-or-dir>")
    matches = node_paths(args[0])
    if not matches:
        die(f"not found: {args[0]}")
    if len(matches) != 1:
        die(f"ambiguous ({len(matches)} matches): {args[0]}")
    old = matches[0]
    destination = args[1].replace("\\", "/")
    if destination.startswith("/"):
        die("destination must be relative to WIKI")
    if destination.endswith("/") or (WIKI / destination).is_dir():
        destination = destination.rstrip("/") + "/" + old.name
    if not destination.endswith(".md"):
        destination += ".md"
    dest = WIKI / pathlib.PurePosixPath(destination)
    if dest.exists():
        die(f"exists: {outpath(dest)}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    old_rel, new_stem = rel(old), dest.stem
    old_abs = old.resolve()
    old.rename(dest)
    updated = 0
    token = re.compile(r"(`+[^`\n]*`+|```.*?```|~~~.*?~~~)|\[\[([^\[\]\n]+)\]\]", re.S)

    def is_old(value, source):
        value = value.strip()
        if value in (old.stem, old_rel, old_rel[:-3]):
            return True
        if "/" in value or value.endswith(".md"):
            return (source.parent / pathlib.PurePosixPath(value)).resolve() == old_abs
        return False

    for path in pages():
        original = path.read_text(encoding="utf-8", errors="replace")
        front_lines, body = frontmatter(path)
        if not front_lines:
            continue
        raw = original.splitlines(keepends=True)
        fence_end = next(i for i in range(1, len(raw)) if raw[i].strip() == "---")
        front = "".join(raw[:fence_end + 1])
        if path.resolve() == dest.resolve():
            front = re.sub(r"(?m)^slug:[ \t]*.*$", f"slug: {new_stem}", front)
        def edge_rewrite(match):
            key, val, comment = match.group(1), match.group(2), match.group(3) or ""
            values = [new_stem if is_old(item, path) else item for item in split_inline(val)]
            return f"{key}: [{', '.join(values)}]{comment}"
        front = re.sub(r"(?m)^(supersedes|contradicts|related):[ \t]*(\[[^\]\n]*\])([ \t]*#.*)?$", edge_rewrite, front)
        def link_rewrite(match):
            if match.group(1) is not None:
                return match.group(1)
            raw_link = match.group(2)
            target, sep, label = raw_link.partition("|")
            return f"[[{new_stem}{sep}{label}]]" if is_old(target, path) else match.group(0)
        rewritten = front + token.sub(link_rewrite, "".join(raw[fence_end + 1:]))
        if rewritten != original:
            path.write_text(rewritten, encoding="utf-8")
            updated += 1
    cmd_index(silent=True)
    print(f"moved {destination}; updated {updated} files")
    return 0


def cmd_housekeep(args):
    apply = bool(args and args[0] == "--apply")
    now = TODAY
    all_before = pages()
    page_count = len(all_before)
    reports = WIKI / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    report = reports / f"{TODAY.isoformat()}.md"
    archived, archive_items, no_date, collisions = 0, [], [], []
    for path in all_before:
        if field(path, "status") != "obsolete":
            continue
        since = field(path, "obsolete_since")
        if not since:
            no_date.append(f"- {rel(path)} (obsolete, no obsolete_since)\n")
            continue
        try:
            age = (now - dt.date.fromisoformat(since)).days
        except ValueError:
            age = 0
        if age < ARCHIVE_DAYS:
            continue
        archive_items.append(f"- {rel(path)} (obsolete {age}d)\n")
        if apply:
            dest_dir = WIKI / "archive" / path.parent.name
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / path.name
            if dest.exists():
                collisions.append(f"- {rel(path)} -> archive/{path.parent.name}/{path.name} exists, skipped\n")
            else:
                shutil.move(outpath(path), outpath(dest))
                archived += 1
    if apply:
        archive_items = []
        cmd_index(silent=True)
        kept = sorted((p for p in reports.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in kept[REPORTS_KEEP:]:
            old.unlink()
    promote, verify = [], []
    for path in pages():
        rec = field(path, "recurrence")
        if not rec.isdigit():
            rec = "1"
        if int(rec) >= 2:
            promote.append(f"- {rel(path)} (recurrence {rec})\n")
        seen = field(path, "last_verified") or field(path, "last_seen") or TODAY.isoformat()
        try:
            age = age_days(seen)
        except ValueError:
            age = 0
        status = field(path, "status")
        if age >= STALE_DAYS and status != "obsolete":
            verify.append(f"- {rel(path)} ({age}d, {status})\n")
    if page_count >= DUP_MIN_PAGES:
        token_sets = []
        for path in pages():
            words = {w for w in re.split(r"[^a-z0-9]+", field(path, "oneliner").lower()) if len(w) > 3}
            token_sets.append((rel(path), words))
        duplicates = []
        for i, (left, a) in enumerate(token_sets):
            for right, b in token_sets[i + 1:]:
                union = a | b
                if union:
                    overlap = int(len(a & b) * 100 / len(union))
                    if overlap >= DUP_JACCARD:
                        duplicates.append(f"- {left}  <->  {right}  ({overlap}% overlap)\n")
        dup_list = "".join(duplicates)
    else:
        dup_list = f"- skipped: {page_count} pages, scan starts at {DUP_MIN_PAGES}\n"
    lessons = WIKI / "LESSONS.md"
    lesson_rows = 0
    if lessons.exists():
        for line in lessons.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("|") and not re.match(r"\| *---", line) and not re.match(r"\| *Rule", line):
                lesson_rows += 1
    with report.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(f"# Wiki housekeeping — {TODAY.isoformat()}\n\n")
        stream.write(f"Thresholds: stale **{STALE_DAYS}d**, archive obsolete after **{ARCHIVE_DAYS}d**, LESSONS max **{LESSONS_MAX} rows**, duplicate >= **{DUP_JACCARD}%** oneliner overlap (scan starts at {DUP_MIN_PAGES} pages).\n\n")
        stream.write(f"Pages: {page_count} | LESSONS rows: {lesson_rows} | mode: {'--apply' if apply else '--report'}\n\n")
        archive_text = "".join(archive_items) if archive_items else "- none\n"
        stream.write(f"## Archive queue (moved now: {archived})\n\n{archive_text}")
        if collisions:
            stream.write("\n## Archive collisions (not moved)\n\n" + "".join(collisions))
        if no_date:
            stream.write("\n## Obsolete without obsolete_since\n\n" + "".join(no_date))
        stream.write("\n## Promote to LESSONS.md\n\n" + "".join(promote or ["- none\n"]))
        stream.write(f"\n## Verify or mark obsolete (last_verified older than {STALE_DAYS}d)\n\n" + "".join(verify or ["- none\n"]))
        stream.write("\n## Duplicate candidates\n\n" + dup_list)
        if lesson_rows > LESSONS_MAX:
            stream.write(f"\n## LESSONS.md too long\n\n- {lesson_rows} rows, max {LESSONS_MAX}: promote to AGENTS.md or drop the dead ones\n")
        stream.write(f"\n---\nNo page is deleted. `--apply` moves obsolete pages (age counted from `obsolete_since`) into `archive/`, and never overwrites an existing archived file. `reports/` keeps the newest {REPORTS_KEEP}.\n")
    print(f"report: {outpath(report)}")
    print(f"pages {page_count} | archived {archived} | promote {len(promote)} | stale {len(verify)} | lessons rows {lesson_rows}/{LESSONS_MAX}")
    return 0


def cmd_init(args):
    global WIKI
    target = pathlib.Path(args[0]) if args else WIKI
    assets = PKG / "assets"
    if not assets.is_dir() and (WIKI / "templates").is_dir():
        assets = WIKI
    if not assets.is_dir():
        die("no assets found next to the script")
    in_place = False
    if target.is_dir() and any(target.iterdir()):
        if (target / "scripts/wiki").is_file() and (target / "assets").is_dir():
            in_place = True
        else:
            die(f"target is not empty and is not this package: {outpath(target)}")
    for name in ("solutions", "facts", "templates", "reports", "archive", ".raw"):
        (target / name).mkdir(parents=True, exist_ok=True)
    for name in ("README.md", "LESSONS.md"):
        source, dest = assets / name, target / name
        if source.is_file() and not dest.exists():
            shutil.copyfile(source, dest)
    entry = assets / "templates/entry.md"
    if not entry.is_file():
        entry = assets / "entry.md"
    if entry.is_file() and not (target / "templates/entry.md").exists():
        shutil.copyfile(entry, target / "templates/entry.md")
    agents = assets / "AGENTS-block.md"
    if agents.is_file() and not (target / "AGENTS-snippet.md").exists():
        shutil.copyfile(agents, target / "AGENTS-snippet.md")
    if not in_place and not (target / ".gitignore").exists():
        (target / ".gitignore").write_text("/.raw/\n/.dream/\n", encoding="utf-8")
    old_home = os.environ.get("WIKI_HOME")
    os.environ["WIKI_HOME"] = outpath(target)
    WIKI = target
    cmd_index(silent=True)
    if old_home is None:
        os.environ.pop("WIKI_HOME", None)
    else:
        os.environ["WIKI_HOME"] = old_home
    script_dir = pathlib.Path(__file__).resolve().parent
    target_display, script_display = outpath(target), outpath(script_dir)
    print(f"wiki:  {target_display}" + (" (legacy in-place layout; use a separate content root for dream commits)" if in_place else ""))
    print(f"code:  {script_display}/wiki")
    print(f"\nnext:\n  1. mkdir -p ~/.local/bin && ln -sf \"{script_display}/wiki\" ~/.local/bin/wiki")
    print(f"  2. set WIKI_HOME=\"{target_display}\" and add ~/.local/bin to PATH")
    print(f"  3. append {target_display}/AGENTS-snippet.md to your agents instruction file")
    print(f"  4. git -C \"{target_display}\" init              # local content history, before dream")
    return 0


def cmd_dream(args):
    sub = args[0] if args else "status"
    rest = args[1:]
    workflow = PKG / "scripts/dream-workflow.py"
    exporter = PKG / "scripts/dream-export.py"
    if sub == "export":
        command = [sys.executable, outpath(exporter), "--content-root", outpath(WIKI), *rest]
    elif sub in {"begin", "progress", "read", "source", "recover", "ack", "complete", "own", "amend", "resolve", "commit", "status"}:
        action = "status" if sub == "progress" else sub
        command = [sys.executable, outpath(workflow), "--root", outpath(WIKI), action, *rest]
    else:
        die("usage: wiki dream <export|begin|progress|read|source|recover|ack|complete|own|amend|resolve|commit|status> [options]")
    if not (exporter if sub == "export" else workflow).is_file():
        die(f"missing {outpath(exporter if sub == 'export' else workflow)}")
    return subprocess.run(command, cwd=PKG).returncode


def usage():
    print("Usage: wiki init [target] | wiki find [--all] <terms> | wiki show <slug> | wiki new <domain> <slug>")
    print("       wiki index | wiki lint | wiki verify [--migration] | wiki stale")


def main(argv):
    if not argv:
        usage()
        return 1
    command, args = argv[0], argv[1:]
    handlers = {
        "find": cmd_find, "show": cmd_show, "mv": cmd_mv,
        "verify": cmd_verify, "list": lambda _: cmd_list(),
        "new": cmd_new, "index": lambda _: cmd_index(),
        "lint": lambda _: cmd_lint(), "housekeep": cmd_housekeep,
        "init": cmd_init, "dream": cmd_dream,
    }
    if command == "stale":
        return cmd_stale()
    if command not in handlers:
        usage()
        return 1
    return handlers[command](args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
