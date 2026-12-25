"""Compare documented hiring snapshots without network calls or external packages."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re

CHANGES = {"new", "revised", "reopened"}
JOB_FIELDS = ("title", "department", "location", "description")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(value):
    require(isinstance(value, str), "expected text")
    return " ".join(value.split())


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value), "invalid identifier")
    return value


def fraction(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


@dataclass
class Posting:
    details: dict
    first_seen: datetime
    last_seen: datetime
    missing_since: datetime | None = None
    removed: bool = False
    changes: set[str] = field(default_factory=set)

    def observe(self, details, timestamp):
        changes = set()
        if self.removed:
            changes.add("reopened")
        before = self.details
        # A failed detail fetch should not overwrite a saved description.
        if not details["description"]:
            details = {**details, "description": before["description"]}
        if not before["description"] and details["description"]:
            changes.add("text_added")
            before = {**before, "description": details["description"]}
        if before != details:
            changes.add("revised")
        self.details = details
        self.removed = False
        self.missing_since = None
        self.last_seen = timestamp
        self.changes.update(changes)
        return changes

    def observe_absence(self, timestamp):
        if self.removed:
            return set()
        if self.missing_since is None:
            self.missing_since = timestamp
            return {"missing"}
        if timestamp - self.missing_since >= timedelta(hours=24):
            self.removed = True
            return {"removed"}
        return set()


def normalize_jobs(rows):
    require(type(rows) is list, "jobs must be a list")
    jobs = {}
    conflict = False
    for row in rows:
        require(type(row) is dict and row.keys() == {"id", *JOB_FIELDS}, "job fields")
        key = identifier(row["id"])
        details = {k: clean(row[k]) for k in JOB_FIELDS}
        require(details["title"] and details["location"], "empty title or location")
        if key in jobs and details != jobs[key]:
            conflict = True
        jobs[key] = details
    return jobs, conflict


class Board:
    """One employer, one comparable source scope and one review interval."""

    def __init__(self, company):
        self.company = identifier(company)
        self.scope = None
        self.previous_size = None
        self.last_scan = None
        self.postings = {}

    def ingest(self, scan):
        require(type(scan) is dict and scan.keys() == {
            "company", "scope", "at", "reported", "parse_ok", "jobs"
        }, "scan fields")
        require(scan["company"] == self.company, "company mismatch")
        scope = identifier(scan["scope"])
        at = datetime.fromisoformat(scan["at"])
        require(at.utcoffset() is not None, "timestamp needs a UTC offset")
        require(self.last_scan is None or at > self.last_scan, "out-of-order scan")
        total = scan["reported"]
        require(type(total) is int and total >= 0 and type(scan["parse_ok"]) is bool, "invalid counts")
        jobs, conflict = normalize_jobs(scan["jobs"])
        count = len(jobs)
        bodies = sum(bool(row["description"]) for row in jobs.values())
        issues = []
        if not scan["parse_ok"]:
            issues.append("parse_error")
        if count != total:
            issues.append("count_mismatch")
        if conflict:
            issues.append("conflicting_id")
        if self.scope is not None and scope != self.scope:
            issues.append("scope_change")
        if self.previous_size is not None and count * 5 < self.previous_size * 4:
            issues.append("large_drop")

        self.last_scan = at
        result = {
            "company": self.company, "at": at.isoformat(), "reported": total, "distinct": count,
            "with_text": bodies, "list_coverage": fraction(count, total),
            "text_per_saved": fraction(bodies, count), "text_per_listed": fraction(bodies, total),
            "issues": issues, "events": {}
        }
        if issues:
            # Positive sightings in a partial scan can break an absence streak.
            # Never infer an absence, edit, reopening or new baseline from it.
            if self.scope == scope and scan["parse_ok"] and not conflict:
                for key in self.postings.keys() & jobs.keys():
                    post = self.postings[key]
                    if not post.removed:
                        post.missing_since = None
                        post.last_seen = at
            return result

        baseline = self.scope is None
        self.scope = scope
        self.previous_size = count
        historical = {(p.details["title"], p.details["location"]) for p in self.postings.values()}
        for key, details in sorted(jobs.items()):
            if key in self.postings:
                changes = self.postings[key].observe(details, at)
            else:
                if baseline:
                    changes = {"baseline"}
                elif (details["title"], details["location"]) in historical:
                    changes = {"possible_repost"}
                else:
                    changes = {"new"}
                self.postings[key] = Posting(details, at, at, changes=changes.copy())
            if changes:
                result["events"][key] = sorted(changes)
        for key in sorted(self.postings.keys() - jobs.keys()):
            changes = self.postings[key].observe_absence(at)
            if changes:
                result["events"][key] = sorted(changes)
        return result

    def shortlist(self, baseline=False, rotation=0):
        candidates = []
        for key, post in self.postings.items():
            if post.removed or post.missing_since or not post.details["description"]:
                continue
            if not baseline and not post.changes.intersection(CHANGES | {"possible_repost"}):
                continue
            candidates.append((key, post))
        seen = set()
        unique = []
        for key, post in sorted(candidates, key=lambda item: (-priority(item[1]), item[0])):
            title = post.details["title"].casefold()
            if title not in seen:
                unique.append((key, post))
                seen.add(title)
        selected = unique[:12]
        reserve = sorted(unique[12:])
        if reserve:
            start = rotation % len(reserve)
            selected += (reserve[start:] + reserve[:start])[:2]
        return dict(selected)


def priority(post):
    """Illustrative English term groups, counted once per group."""
    title = post.details["title"].lower()
    body = post.details["description"].lower()
    groups = [
        (6, r"manufacturing|launch|retail|inventory|distribution|commercialization"),
        (4, r"robotics|hardware|chip|energy|infrastructure|partner"),
        (3, r"director|head of|architect"),
        (1, r"research|engineering|design|product"),
        (-7, r"internship|talent pool|expression of interest"),
    ]
    points = sum(weight for weight, terms in groups if re.search(terms, title))
    if re.search(r"from scratch|from the ground up|zero to one", body):
        points += 4
    if post.changes & CHANGES:
        points += 2
    return points


def assess(proposal, selections, baseline=False):
    """Check an analyst's coded proposal against the selected job evidence."""
    require(type(proposal) is dict and proposal.keys() == {
        "company", "ids", "observation", "hypothesis", "alternative", "next_check",
        "novelty", "importance", "evidence", "verified_context", "veto"
    }, "proposal fields")
    for field_name in ("observation", "hypothesis", "alternative", "next_check"):
        require(clean(proposal[field_name]), "empty research note")
    company = identifier(proposal["company"])
    ids = proposal["ids"]
    require(type(ids) is list and 1 <= len(ids) <= 4 and all(identifier(i) for i in ids)
            and len(set(ids)) == len(ids), "invalid citations")
    require(company in selections and all(i in selections[company] for i in ids), "unknown citation")
    jobs = [selections[company][i] for i in ids]
    for key in ("novelty", "importance", "evidence"):
        require(type(proposal[key]) is int and 0 <= proposal[key] <= 5, "invalid rating")
    require(all(type(proposal[k]) is bool for k in ("veto", "verified_context")), "review flags")
    novelty = proposal["novelty"] if proposal["verified_context"] else min(2, proposal["novelty"])
    support = {1: 1, 2: 4}.get(len({j.details["title"].casefold() for j in jobs}), 5)
    timing = 4 if any(j.changes & CHANGES for j in jobs) else 1
    weighted = 25 * novelty + 25 * proposal["importance"] + 20 * proposal["evidence"] + 15 * support
    if baseline:
        denominator = 85
    else:
        weighted += 15 * timing
        denominator = 100
    score = (20 * weighted + denominator // 2) // denominator
    eligible = not proposal["veto"] and proposal["evidence"] >= 3 and score >= 65
    return {"company": company, "ids": ids, "novelty": novelty, "support": support,
            "timing": None if baseline else timing, "score": score, "eligible": eligible}


def review(data):
    require(type(data) is dict and data.keys() == {"mode", "rotation", "scans", "proposals"}, "input fields")
    require(data["mode"] in ("baseline", "weekly"), "invalid review mode")
    require(type(data["rotation"]) is int and data["rotation"] >= 0, "invalid rotation")
    require(type(data["scans"]) is list and data["scans"], "missing scans")
    require(type(data["proposals"]) is list and len(data["proposals"]) <= 6, "too many proposals")
    baseline = data["mode"] == "baseline"
    boards, reports = {}, []
    for scan in data["scans"]:
        require(type(scan) is dict and "company" in scan, "missing company")
        company = identifier(scan["company"])
        board = boards.setdefault(company, Board(company))
        if baseline:
            require(board.scope is None, "baseline accepts one complete scan per company")
        reports.append(board.ingest(scan))
    selected = {name: board.shortlist(baseline, data["rotation"]) for name, board in boards.items()}
    ratings = [assess(p, selected, baseline) for p in data["proposals"]]
    ranked = sorted(range(len(ratings)), key=lambda i: -ratings[i]["score"])
    retained = [i + 1 for i in ranked if ratings[i]["eligible"]][:5]
    counts = Counter(event for r in reports for changes in r["events"].values() for event in changes)
    return {"scans": reports, "event_counts": dict(counts),
            "shortlists": {name: list(rows) for name, rows in selected.items()},
            "ratings": ratings, "retained_proposal_numbers": retained}
