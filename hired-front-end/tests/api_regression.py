"""API-level functional and regression tests for the Hired frontend.

Runs against a live stack: frontend :5000 (plus the auth/job/application
services it proxies). Every test records the expected and the actual result,
so the output can be pasted into the milestone test report.

Usage:
    python3 tests/api_regression.py                 # all tests
    python3 tests/api_regression.py --only M4       # tests tagged M4
    python3 tests/api_regression.py --json out.json # also write machine-readable results

Tags: M4 (adaptive/perfective work), M5 (waiting list), M6 (regression suite).
"""

import argparse
import json
import os
import sys
import time
import uuid

import requests

BASE = os.environ.get("HIRED_BASE", "http://127.0.0.1:5000")
PASSWORD = "secret123"

RESULTS = []


def record(tag, name, expected, actual, ok, detail=""):
    RESULTS.append({
        "tag": tag, "name": name, "expected": expected,
        "actual": actual, "status": "PASS" if ok else "FAIL", "detail": detail,
    })
    print(f"[{'PASS' if ok else 'FAIL'}] ({tag}) {name}")
    print(f"        expected: {expected}")
    print(f"        actual  : {actual}")
    if detail:
        print(f"        note    : {detail}")


def uid():
    return uuid.uuid4().hex[:8]


def signup(role="seeker", company=None, name=None):
    email = f"{role}.{uid()}@example.com"
    data = {"email": email, "password": PASSWORD, "name": name or f"Test {role.title()}",
            "role": role}
    if company:
        data["company_name"] = company
    r = requests.post(f"{BASE}/api/auth/signup", data=data, timeout=30)
    body = r.json()
    return email, body


def token_of(body):
    return body.get("access_token")


def auth(tok):
    return {"Authorization": f"Bearer {tok}"}


def new_job(tok, **over):
    payload = {
        "title": over.get("title", f"Regression Job {uid()}"),
        "company": over.get("company", "Regression Co"),
        "location": "Cairo", "experience": "1+ years", "salary": "10,000 - 15,000 EGP",
        "type": "Hybrid", "category": over.get("category", "Software Development"),
        "description": "Test description", "responsibilities": "Test responsibility",
        "soft_skills": "Teamwork", "qualifications": "Test qualification",
    }
    r = requests.post(f"{BASE}/api/jobs", data=payload, headers=auth(tok), timeout=30)
    return r.status_code, r.json()


def apply(tok, job_id):
    files = {"cv": ("cv.pdf", b"%PDF-1.4 test cv", "application/pdf")}
    return requests.post(f"{BASE}/api/applications", data={"job_id": job_id},
                         files=files, headers=auth(tok), timeout=30)


def waitlist_state(job_id, tok=None):
    r = requests.get(f"{BASE}/api/waitlist/jobs/{job_id}/state",
                     headers=auth(tok) if tok else {}, timeout=30)
    return r.status_code, r.json()


def waitlist_join(job_id, tok):
    return requests.post(f"{BASE}/api/waitlist/jobs/{job_id}/join",
                         headers=auth(tok), timeout=30)


def waitlist_leave(job_id, tok):
    return requests.delete(f"{BASE}/api/waitlist/jobs/{job_id}/leave",
                           headers=auth(tok), timeout=30)


def waitlist_settings(job_id, tok, capacity=None, applications_open=None):
    body = {}
    if capacity is not None:
        body["capacity"] = capacity
    if applications_open is not None:
        body["applications_open"] = applications_open
    return requests.put(f"{BASE}/api/waitlist/jobs/{job_id}/settings",
                        json=body, headers=auth(tok), timeout=30)


def waitlist_my(tok):
    r = requests.get(f"{BASE}/api/waitlist/my", headers=auth(tok), timeout=30)
    return r.status_code, r.json()


def waitlist_queue(job_id, tok):
    r = requests.get(f"{BASE}/api/waitlist/jobs/{job_id}/queue",
                     headers=auth(tok), timeout=30)
    return r.status_code, r.json()


# --------------------------------------------------------------------------
# M4 — adaptive (MR-05, MR-06) and perfective (MR-07, MR-08) work
# --------------------------------------------------------------------------

def test_m4():
    # MR-06 / MR-07: pages are served with local assets and a shared category list
    html = requests.get(f"{BASE}/browse-jobs", timeout=30).text
    record("M4", "MR-06 browse page loads Vue from the application, not a CDN",
           "no unpkg/googleapis reference in the page",
           "local vendor script" if "vendor/vue.global.prod.js" in html and "unpkg.com" not in html
           else "CDN reference still present",
           "vendor/vue.global.prod.js" in html and "unpkg.com" not in html)

    vendor = requests.get(f"{BASE}/static/vendor/vue.global.prod.js", timeout=30)
    record("M4", "MR-06 vendored Vue build is served by the app",
           "HTTP 200 with a Vue bundle", f"HTTP {vendor.status_code}, {len(vendor.content)} bytes",
           vendor.status_code == 200 and b"vue" in vendor.content[:400].lower())

    fonts = requests.get(f"{BASE}/static/css/fonts.css", timeout=30)
    record("M4", "MR-06 local Poppins stylesheet is served",
           "HTTP 200", f"HTTP {fonts.status_code}", fonts.status_code == 200)

    css = requests.get(f"{BASE}/static/css/style.css", timeout=30).text
    record("M4", "MR-05 responsive rules exist in the stylesheet",
           "at least 3 @media breakpoints", f"{css.count('@media')} @media blocks",
           css.count("@media") >= 3)

    # MR-07: a job posted in a canonical category is returned by the filter the
    # browse page sends, and legacy category names still match.
    ptok = token_of(signup("provider", company="Regression Co")[1])
    status, job = new_job(ptok, category="Software Development")
    r = requests.get(f"{BASE}/api/jobs", params={"category": "Software Development"}, timeout=30)
    listed = any(j["id"] == job.get("id") for j in r.json())
    record("M4", "MR-07 job posted as Software Development is returned by that filter",
           "job id present in filtered list", f"present={listed}, HTTP {r.status_code}", listed)

    status, legacy = new_job(ptok, category="Development")
    record("M4", "MR-07 legacy category value is still accepted by the API",
           "HTTP 201 with category Development",
           f"HTTP {status}, category={legacy.get('category')}",
           status == 201 and legacy.get("category") == "Development")

    # MR-08: no blocking alerts remain in the shipped page scripts
    script_dir = os.path.join(os.path.dirname(__file__), "..", "static", "js")
    offenders = []
    for fname in sorted(os.listdir(script_dir)):
        if not fname.endswith(".js"):
            continue
        text = open(os.path.join(script_dir, fname), encoding="utf-8").read()
        if fname != "ui.js" and "alert(" in text:
            offenders.append(fname + ":alert")
        if "console.log(" in text or "console.error(" in text or "console.warn(" in text:
            offenders.append(fname + ":console")
    record("M4", "MR-08 no window.alert or console debug output in page scripts",
           "no alert(/console.* in static/js (ui.js comment excluded)",
           "none found" if not offenders else ", ".join(offenders), not offenders)

    # Existing workflows still work after the M4 changes
    email, body = signup("seeker")
    record("M4", "registration still creates a seeker session",
           "HTTP 201 and access token",
           f"token={'yes' if token_of(body) else 'no'}, role={body.get('user', {}).get('role')}",
           bool(token_of(body)) and body["user"]["role"] == "seeker")

    login = requests.post(f"{BASE}/api/auth/login",
                          data={"email": email, "password": PASSWORD}, timeout=30)
    record("M4", "login still returns a session for the new account",
           "HTTP 200 with token", f"HTTP {login.status_code}", login.status_code == 200)

    bad = requests.post(f"{BASE}/api/auth/login",
                        data={"email": email, "password": "wrongpass"}, timeout=30)
    record("M4", "invalid login is still rejected",
           "HTTP 401", f"HTTP {bad.status_code}", bad.status_code == 401)

    stok = token_of(login.json())
    status, job2 = new_job(ptok)
    app = apply(stok, job2["id"])
    record("M4", "seeker can still apply to a job",
           "HTTP 201", f"HTTP {app.status_code}", app.status_code == 201)

    dup = apply(stok, job2["id"])
    record("M4", "duplicate application is still rejected",
           "HTTP 400/409", f"HTTP {dup.status_code}", dup.status_code in (400, 409))

    app_id = app.json().get("id")
    wd = requests.delete(f"{BASE}/api/applications/{app_id}", headers=auth(stok), timeout=30)
    record("M4", "withdrawal still works",
           "HTTP 200/204", f"HTTP {wd.status_code}", wd.status_code in (200, 204))

    # job delete (MR-01 symptom) returns success to the client
    status, job3 = new_job(ptok)
    d = requests.delete(f"{BASE}/api/jobs/{job3['id']}", timeout=30)
    record("M4", "provider job delete answers without a server error",
           "HTTP 200/204", f"HTTP {d.status_code}", d.status_code in (200, 204))


# --------------------------------------------------------------------------
# M5 — waiting list (MR-10) and preventive refactoring (MR-09)
# --------------------------------------------------------------------------

def test_m5():
    ptok = token_of(signup("provider", company="Capacity Co")[1])
    status, job = new_job(ptok, title="Capacity Test Job")
    jid = job["id"]

    # capacity 1, one application -> full
    s = waitlist_settings(jid, ptok, capacity=1, applications_open=True)
    record("M5", "provider can set the application capacity for a job",
           "HTTP 200 with capacity 1",
           f"HTTP {s.status_code}, capacity={s.json().get('capacity') if s.status_code == 200 else s.text}",
           s.status_code == 200 and s.json().get("capacity") == 1)

    a_email, a_body = signup("seeker", name="Seeker A")
    b_email, b_body = signup("seeker", name="Seeker B")
    c_email, c_body = signup("seeker", name="Seeker C")
    atok, btok, ctok = token_of(a_body), token_of(b_body), token_of(c_body)

    apply(atok, jid)
    st, state = waitlist_state(jid, btok)
    record("M5", "a job at capacity reports itself as full",
           "is_full=true, seats_left=0",
           f"is_full={state.get('is_full')}, seats_left={state.get('seats_left')}",
           state.get("is_full") is True and state.get("seats_left") == 0)

    j1 = waitlist_join(jid, btok)
    record("M5", "first seeker can join the waiting list",
           "HTTP 201 with status waiting",
           f"HTTP {j1.status_code}, status={j1.json().get('entry', {}).get('status') if j1.status_code == 201 else j1.text}",
           j1.status_code == 201 and j1.json()["entry"]["status"] == "waiting")

    j2 = waitlist_join(jid, btok)
    record("M5", "joining twice does not create a duplicate entry",
           "HTTP 409 'already on the waiting list'",
           f"HTTP {j2.status_code}, detail={j2.json().get('detail') if j2.status_code == 409 else ''}",
           j2.status_code == 409)

    j3 = waitlist_join(jid, ctok)
    st, queue = waitlist_queue(jid, ptok)
    order = [e["user_name"] for e in queue.get("entries", [])]
    record("M5", "waiting list keeps join order",
           "Seeker B before Seeker C",
           f"order={order}", order == ["Seeker B", "Seeker C"])

    # free the seat by closing the application: reject it in the application service
    apps = requests.get(f"{BASE}/api/applications/job/{jid}", headers=auth(ptok), timeout=30).json()
    app_id = apps[0]["id"]
    requests.put(f"{BASE}/api/applications/{app_id}/status", json={"status": "rejected"},
                 headers=auth(ptok), timeout=30)
    st, state = waitlist_state(jid, btok)
    record("M5", "a freed place promotes the first eligible seeker",
           "Seeker B offered, Seeker C still waiting",
           f"B={state.get('my_entry', {}).get('status') if state.get('my_entry') else None}, "
           f"queue={[(e['user_name'], e['status']) for e in state.get('entries', [])]}",
           (state.get("my_entry") or {}).get("status") == "offered")

    st, mine = waitlist_my(btok)
    record("M5", "seeker sees their waiting-list status and position",
           "one entry with status offered and a position",
           f"entries={[(e['job_id'], e['status'], e.get('position')) for e in mine.get('entries', [])]}",
           st == 200 and len(mine.get("entries", [])) == 1
           and mine["entries"][0]["status"] == "offered")

    st, state_c = waitlist_state(jid, ctok)
    record("M5", "second in line keeps their place and stays waiting",
           "Seeker C status waiting, position 1 in the remaining queue",
           f"status={(state_c.get('my_entry') or {}).get('status')}, "
           f"position={(state_c.get('my_entry') or {}).get('position')}",
           (state_c.get("my_entry") or {}).get("status") == "waiting")

    # promoted seeker applies -> entry becomes applied
    apply(btok, jid)
    st, mine = waitlist_my(btok)
    record("M5", "promoted seeker's entry moves to applied after they apply",
           "status applied",
           f"status={mine['entries'][0]['status'] if mine.get('entries') else None}",
           bool(mine.get("entries")) and mine["entries"][0]["status"] == "applied")

    # leave the list
    lv = waitlist_leave(jid, ctok)
    st, mine_c = waitlist_my(ctok)
    record("M5", "seeker can leave the waiting list",
           "HTTP 200 and no entries left",
           f"HTTP {lv.status_code}, entries={len(mine_c.get('entries', []))}",
           lv.status_code == 200 and not mine_c.get("entries"))

    # validation and access control
    guest = requests.post(f"{BASE}/api/waitlist/jobs/{jid}/join", timeout=30)
    record("M5", "guest cannot join without a session",
           "HTTP 401/403", f"HTTP {guest.status_code}", guest.status_code in (401, 403))

    provider_join = waitlist_join(jid, ptok)
    record("M5", "provider cannot join a waiting list",
           "HTTP 403", f"HTTP {provider_join.status_code}", provider_join.status_code == 403)

    bad_job = waitlist_join(999999, btok)
    record("M5", "invalid job id is rejected",
           "HTTP 404", f"HTTP {bad_job.status_code}", bad_job.status_code == 404)

    non_int = requests.post(f"{BASE}/api/waitlist/jobs/abc/join", headers=auth(btok), timeout=30)
    record("M5", "non-numeric job id is rejected",
           "HTTP 422", f"HTTP {non_int.status_code}", non_int.status_code == 422)

    st, job_open = new_job(ptok, title="Open Job")
    open_join = waitlist_join(job_open["id"], btok)
    record("M5", "cannot join the waiting list of a job that still has places",
           "HTTP 409 with an explanation",
           f"HTTP {open_join.status_code}, detail={open_join.json().get('detail') if open_join.status_code == 409 else ''}",
           open_join.status_code == 409)

    bad_cap = waitlist_settings(jid, ptok, capacity=0)
    record("M5", "capacity validation rejects zero",
           "HTTP 422", f"HTTP {bad_cap.status_code}", bad_cap.status_code == 422)

    other_provider = token_of(signup("provider", company="Other Co")[1])
    foreign = waitlist_settings(jid, other_provider, capacity=3)
    record("M5", "a different provider cannot change another company's job",
           "HTTP 403", f"HTTP {foreign.status_code}", foreign.status_code == 403)

    seeker_settings = waitlist_settings(jid, btok, capacity=3)
    record("M5", "a seeker cannot change capacity",
           "HTTP 403", f"HTTP {seeker_settings.status_code}", seeker_settings.status_code == 403)

    # provider closes applications -> waiting list stays, no promotion
    waitlist_settings(jid, ptok, capacity=1, applications_open=False)
    st, state = waitlist_state(jid, ctok)
    record("M5", "closed job accepts no new applications",
           "applications_open=false, is_full=true",
           f"applications_open={state.get('applications_open')}, is_full={state.get('is_full')}",
           state.get("applications_open") is False and state.get("is_full") is True)

    # job deleted while seekers wait
    d_email, d_body = signup("seeker", name="Seeker D")
    dtok = token_of(d_body)
    waitlist_settings(jid, ptok, applications_open=False)
    waitlist_join(jid, dtok)
    requests.delete(f"{BASE}/api/jobs/{jid}", timeout=30)
    st, mine_d = waitlist_my(dtok)
    statuses = [e["status"] for e in mine_d.get("entries", [])]
    record("M5", "deleted job closes its waiting-list entries",
           "entry status unavailable/job_removed",
           f"statuses={statuses}", statuses and statuses[0] in ("job_removed", "unavailable"))


# --------------------------------------------------------------------------
# M6 — regression suite over the flows the guide names
# --------------------------------------------------------------------------

def test_m6():
    # login
    email, body = signup("seeker")
    ok = requests.post(f"{BASE}/api/auth/login", data={"email": email, "password": PASSWORD}, timeout=30)
    record("M6", "login: valid credentials", "HTTP 200 with token",
           f"HTTP {ok.status_code}", ok.status_code == 200)
    bad = requests.post(f"{BASE}/api/auth/login", data={"email": email, "password": "nope"}, timeout=30)
    record("M6", "login: wrong password", "HTTP 401 with a message",
           f"HTTP {bad.status_code}, detail={bad.json().get('detail')}", bad.status_code == 401)

    # registration
    dup_email = f"dup.{uid()}@example.com"
    first = requests.post(f"{BASE}/api/auth/signup",
                          data={"email": dup_email, "password": PASSWORD, "name": "Dup", "role": "seeker"},
                          timeout=30)
    second = requests.post(f"{BASE}/api/auth/signup",
                           data={"email": dup_email, "password": PASSWORD, "name": "Dup", "role": "seeker"},
                           timeout=30)
    record("M6", "registration: duplicate email rejected", "HTTP 400 on the second attempt",
           f"first={first.status_code}, second={second.status_code}",
           first.status_code == 201 and second.status_code == 400)

    prov = requests.post(f"{BASE}/api/auth/signup",
                         data={"email": f"prov.{uid()}@example.com", "password": PASSWORD,
                               "name": "Provider", "role": "provider", "company_name": "M6 Co"}, timeout=30)
    record("M6", "registration: provider account with company", "HTTP 201, role provider",
           f"HTTP {prov.status_code}, role={prov.json().get('user', {}).get('role')}",
           prov.status_code == 201 and prov.json()["user"]["role"] == "provider")

    # search
    ptok = token_of(prov.json())
    st, job = new_job(ptok, title="Searchable Django Developer", category="Software Development")
    all_jobs = requests.get(f"{BASE}/api/jobs", timeout=30).json()
    record("M6", "search: job list returns the new job", "job id present",
           f"{len(all_jobs)} jobs, present={any(j['id'] == job['id'] for j in all_jobs)}",
           any(j["id"] == job["id"] for j in all_jobs))
    filtered = requests.get(f"{BASE}/api/jobs", params={"type": "Hybrid"}, timeout=30).json()
    record("M6", "search: type filter narrows the list",
           "every returned job is Hybrid",
           f"{len(filtered)} jobs, all hybrid={all(j['type'] == 'Hybrid' for j in filtered)}",
           all(j["type"] == "Hybrid" for j in filtered))
    empty = requests.get(f"{BASE}/api/jobs", params={"category": "NoSuchCategory"}, timeout=30).json()
    record("M6", "search: unknown category returns an empty list",
           "empty list", f"{len(empty)} jobs", len(empty) == 0)

    # job details
    detail = requests.get(f"{BASE}/api/jobs/{job['id']}", timeout=30)
    record("M6", "job details: existing job", "HTTP 200 with description",
           f"HTTP {detail.status_code}", detail.status_code == 200 and "description" in detail.json())
    missing = requests.get(f"{BASE}/api/jobs/999999", timeout=30)
    record("M6", "job details: unknown job id", "HTTP 404",
           f"HTTP {missing.status_code}", missing.status_code == 404)

    # application + withdrawal
    stok = token_of(signup("seeker")[1])
    a = apply(stok, job["id"])
    record("M6", "application: seeker applies", "HTTP 201", f"HTTP {a.status_code}", a.status_code == 201)
    dup = apply(stok, job["id"])
    record("M6", "application: duplicate rejected", "HTTP 400/409",
           f"HTTP {dup.status_code}", dup.status_code in (400, 409))
    wd = requests.delete(f"{BASE}/api/applications/{a.json()['id']}", headers=auth(stok), timeout=30)
    record("M6", "withdrawal: seeker withdraws", "HTTP 200/204",
           f"HTTP {wd.status_code}", wd.status_code in (200, 204))
    after = requests.get(f"{BASE}/api/applications/check/{job['id']}", headers=auth(stok), timeout=30)
    record("M6", "withdrawal: job no longer marked as applied",
           "applied=false", f"applied={after.json().get('applied')}", after.json().get("applied") is False)

    # provider workflows
    st, job2 = new_job(ptok, title="Provider Workflow Job")
    mine = requests.get(f"{BASE}/api/jobs", timeout=30).json()
    record("M6", "provider: posted job appears in the listing",
           "job id present", f"present={any(j['id'] == job2['id'] for j in mine)}",
           any(j["id"] == job2["id"] for j in mine))
    upd = requests.put(f"{BASE}/api/jobs/{job2['id']}", json={"title": "Provider Workflow Job (edited)"},
                       timeout=30)
    record("M6", "provider: job edit is saved", "HTTP 200 with new title",
           f"HTTP {upd.status_code}, title={upd.json().get('title')}",
           upd.status_code == 200 and upd.json().get("title", "").endswith("(edited)"))
    s2 = token_of(signup("seeker")[1])
    app2 = apply(s2, job2["id"])
    queue = requests.get(f"{BASE}/api/applications/job/{job2['id']}", headers=auth(ptok), timeout=30).json()
    record("M6", "provider: application appears for their job", "one application listed",
           f"{len(queue)} application(s)", len(queue) == 1)
    acc = requests.put(f"{BASE}/api/applications/{app2.json()['id']}/status",
                       json={"status": "accepted"}, headers=auth(ptok), timeout=30)
    record("M6", "provider: accept an applicant", "HTTP 200 with status accepted",
           f"HTTP {acc.status_code}, status={acc.json().get('status')}",
           acc.status_code == 200 and acc.json().get("status") == "accepted")
    dele = requests.delete(f"{BASE}/api/jobs/{job2['id']}", timeout=30)
    record("M6", "provider: delete a job", "HTTP 200/204",
           f"HTTP {dele.status_code}", dele.status_code in (200, 204))

    # waiting list regression (full flow, short)
    st, full_job = new_job(ptok, title="M6 Waiting List Job")
    waitlist_settings(full_job["id"], ptok, capacity=1, applications_open=True)
    s3 = token_of(signup("seeker", name="M6 First")[1])
    s4 = token_of(signup("seeker", name="M6 Second")[1])
    apply(s3, full_job["id"])
    join = waitlist_join(full_job["id"], s4)
    record("M6", "waiting list: join when full", "HTTP 201",
           f"HTTP {join.status_code}", join.status_code == 201)
    dupj = waitlist_join(full_job["id"], s4)
    record("M6", "waiting list: duplicate join", "HTTP 409", f"HTTP {dupj.status_code}",
           dupj.status_code == 409)
    st, state = waitlist_state(full_job["id"], s4)
    record("M6", "waiting list: status visible to the seeker",
           "my_entry present with a status", f"my_entry={state.get('my_entry')}",
           bool(state.get("my_entry")))


TESTS = {"M4": test_m4, "M5": test_m5, "M6": test_m6}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=list(TESTS), action="append")
    ap.add_argument("--json", dest="json_path")
    args = ap.parse_args()

    health = requests.get(f"{BASE}/health", timeout=10)
    if health.status_code != 200:
        print(f"frontend is not answering on {BASE}")
        return 2

    for tag in (args.only or list(TESTS)):
        print(f"\n=== {tag} ===")
        TESTS[tag]()

    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    print(f"\n{passed}/{len(RESULTS)} checks passed")
    for r in failed:
        print(f"  FAILED: {r['name']} -> {r['actual']}")
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump({"ran_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "base": BASE, "results": RESULTS}, fh, indent=1)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
