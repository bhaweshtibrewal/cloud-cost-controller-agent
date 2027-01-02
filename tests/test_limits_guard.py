import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/cloud-cost-controller-agent/scripts"))
import limits_guard as lg

NOW = dt.datetime(2031, 3, 20, 12, 0, tzinfo=dt.timezone.utc)


def fake_gh(routes):
    def run(cmd):
        assert cmd[:2] == ["gh", "api"], cmd
        path = cmd[2]
        best = max((k for k in routes if path.startswith(k)), key=len, default=None)
        if best is not None:
            return json.dumps(routes[best])
        raise RuntimeError("no route for " + path)
    return run


REPOS = [{"name": "app", "full_name": "someone/app", "private": True, "pushed_at": "2031-03-19T10:00:00Z"},
         {"name": "site", "full_name": "someone/site", "private": False, "pushed_at": "2031-03-19T10:00:00Z"},
         {"name": "old", "full_name": "someone/old", "private": True, "archived": True, "pushed_at": "2031-03-19T10:00:00Z"}]
MINE = "user/repos?affiliation=owner&visibility=all"


def test_level_thresholds():
    assert lg.level(50, 100, 0.7, 0.9) == "ok"
    assert lg.level(70, 100, 0.7, 0.9) == "WARN"
    assert lg.level(95, 100, 0.7, 0.9) == "ALERT"
    assert lg.level(95, None, 0.7, 0.9) == "NO CAP"


def test_minutes_round_up_and_skip_unbilled():
    runs = {"workflow_runs": [
        {"conclusion": "success", "run_started_at": "2031-03-02T10:00:00Z", "updated_at": "2031-03-02T10:00:30Z"},
        {"conclusion": "failure", "run_started_at": "2031-03-03T10:00:00Z", "updated_at": "2031-03-03T10:02:01Z"},
        {"conclusion": "skipped", "run_started_at": "2031-03-04T10:00:00Z", "updated_at": "2031-03-04T10:09:00Z"}]}
    run = fake_gh({MINE: REPOS, "repos/someone/app/actions/runs": runs})
    rows = lg.check({"meters": [{"name": "m", "kind": "github-actions-minutes", "cap": 4}]}, run, NOW)
    assert rows[0]["used"] == 4, rows  # 1 + 3, the skipped run is free
    assert rows[0]["state"] == "ALERT"
    assert rows[0]["parts"] == {"app": 4}


def test_deployments_count_only_last_day():
    deps = [{"created_at": "2031-03-20T01:00:00Z"}, {"created_at": "2031-03-19T13:00:00Z"}, {"created_at": "2031-03-17T01:00:00Z"}]
    run = fake_gh({"orgs/team/repos?type=all": [dict(REPOS[0], full_name="team/app")], "repos/team/app/deployments": deps})
    rows = lg.check({"meters": [{"name": "d", "kind": "github-deployments-24h", "org": "team", "cap": 10}]}, run, NOW)
    assert rows[0]["used"] == 2 and rows[0]["state"] == "ok"


def test_last_run_red_and_stale():
    red = {"workflow_runs": [{"conclusion": "failure", "created_at": "2031-03-20T02:00:00Z"}]}
    old = {"workflow_runs": [{"conclusion": "success", "created_at": "2031-03-15T02:00:00Z"}]}
    m = {"name": "n", "kind": "github-last-run", "repo": "a/b", "workflow": "ci.yml"}
    assert lg.check({"meters": [m]}, fake_gh({"repos/a/b": red}), NOW)[0]["state"] == "ALERT"
    stale = lg.check({"meters": [m]}, fake_gh({"repos/a/b": old}), NOW)[0]
    assert stale["state"] == "WARN" and "stale" in stale["detail"]


def test_failed_read_is_not_zero():
    def broken(cmd):
        raise RuntimeError("not signed in")
    rows = lg.check({"meters": [{"name": "x", "kind": "github-deployments-24h", "cap": 3}]}, broken, NOW)
    assert rows[0]["state"] == "NOT READ" and "used" not in rows[0]
    assert "unknown, not as zero" in lg.render(rows)


def test_command_and_static_meters():
    rows = lg.check({"meters": [
        {"name": "c", "kind": "command", "command": ["x"], "cap": 1000},
        {"name": "s", "kind": "static", "used": 8, "cap": 10}]}, lambda cmd: "sent: 1,250 messages\n", NOW, commands=True)
    assert rows[0]["used"] == 1250 and rows[0]["state"] == "ALERT"
    assert rows[1]["state"] == "WARN"
    assert lg.exit_code(rows, "never") == 0 and lg.exit_code(rows, "alert") == 2


def test_example_config_has_no_caps():
    assert all(m.get("cap") is None for m in lg.EXAMPLE["meters"])


def test_public_listing_is_never_used():
    run = fake_gh({"users/": [{"name": "x", "full_name": "a/x", "private": False}]})
    rows = lg.check({"meters": [{"name": "m", "kind": "github-actions-minutes", "cap": 10}]}, run, NOW)
    assert rows[0]["state"] == "NOT READ", rows


def test_no_private_repos_is_said_not_hidden():
    run = fake_gh({MINE: [REPOS[1]]})
    rows = lg.check({"meters": [{"name": "m", "kind": "github-actions-minutes", "cap": 10}]}, run, NOW)
    assert rows[0]["state"] == "NOT READ" and lg.exit_code(rows, "alert") == 3
    assert "no private repos visible" in lg.render(rows)


# --- hard inputs that used to give a false "ok" ------------------------------------------------------------
def one(meter, run=None, **config):
    return lg.check({"meters": [dict({"name": "m"}, **meter)], **config}, run, NOW, commands=True)[0]


def cli(data, *args):
    import contextlib
    import io
    import tempfile
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        p = pathlib.Path(tmp) / "limits.json"
        p.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        code = lg.main(["check", str(p), "--profile", str(p.parent / "none.md"), *args])
    return code, out.getvalue()


OK = {"name": "ok", "kind": "static", "used": 1, "cap": 100}


def test_a_gate_does_not_stay_green_on_an_unread_meter():
    for bad in ({"name": "x", "kind": "static", "used": "lots", "cap": 5}, {"name": "x", "kind": "static", "used": 5, "cap": None}):
        for gate in ("alert", "warn"):
            assert cli({"meters": [OK, bad]}, "--fail-on", gate)[0] == 3
        assert cli({"meters": [OK, bad]})[0] == 0
    assert cli({"meters": [OK]}, "--fail-on", "alert")[0] == 0
    assert cli({"meters": [dict(OK, used=99), {"name": "x", "kind": "nope"}]}, "--fail-on", "alert")[0] == 2


def test_nothing_read_is_never_exit_0():
    assert cli({"meters": [{"name": "x", "kind": "nope"}]})[0] == 3
    for empty in ({"meters": []}, {}, [], b"not json"):
        code, out = cli(empty)
        assert code == 2 and "error" in out, out


def test_a_command_that_prints_two_numbers_is_not_guessed():
    m = {"kind": "command", "command": ["x"], "cap": 3000}
    for text in ("Emails sent in the last 30 days: 2,950", "2950 of 3000", "2.9k", "98%", "1,5", "-4", "none"):
        assert one(m, lambda c, t=text: t)["state"] == "NOT READ", text
    for text in ("2950\n", "sent: 2,950 messages", "2950.0"):
        assert one(m, lambda c, t=text: t)["state"] == "ALERT", text


def test_warn_and_alert_written_as_percent():
    m = {"kind": "static", "used": 499, "cap": 500}
    assert one(m, warn=70, alert=90)["state"] == "ALERT" and one(m, warn="70%", alert="90%")["state"] == "ALERT"
    assert one(dict(m, used=400), warn=70, alert=90)["state"] == "WARN"
    assert cli({"meters": [OK], "alert": 900})[0] == 2


def test_a_cap_of_zero_with_usage_is_an_alert_and_odd_numbers_are_not_read():
    assert one({"kind": "static", "used": 5, "cap": 0})["state"] == "ALERT"
    for used, cap in ((float("nan"), 5), (-1, 5), (1, -5), (1, "500")):
        assert one({"kind": "static", "used": used, "cap": cap})["state"] == "NOT READ", (used, cap)


def test_last_run_asks_for_finished_runs_only():
    asked = []

    def run(cmd):
        asked.append(cmd[2])
        return json.dumps({"workflow_runs": []})
    m = {"kind": "github-last-run", "repo": "a/b", "workflow": "ci.yml"}
    assert one(m, run)["state"] == "NOT READ" and "status=completed" in asked[0]


def test_a_count_that_was_cut_off_is_not_a_count():
    rows = [{"created_at": "2031-03-20T01:00:00Z"}] * 100
    run = fake_gh({MINE: REPOS[:1], "repos/someone/app/deployments": rows})
    assert one({"kind": "github-deployments-24h", "cap": 100000}, run)["state"] == "NOT READ"
    pages = []
    day = {"conclusion": "success", "run_started_at": "2031-03-02T10:00:00Z", "updated_at": "2031-03-02T10:00:30Z"}

    def capped(cmd):  # GitHub answers 1,000 runs and then empty pages
        if "/actions/runs" not in cmd[2]:
            return json.dumps(REPOS[:1])
        pages.append(cmd[2])
        return json.dumps({"workflow_runs": [day] * 100 if len(pages) <= 10 else []})
    assert one({"kind": "github-actions-minutes", "cap": 100000}, capped)["state"] == "NOT READ"


def test_config_with_a_byte_order_mark_is_read():
    assert cli(json.dumps({"meters": [OK]}).encode("utf-8-sig"))[0] == 0


def test_a_config_cannot_run_a_program_without_the_flag():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        ran = pathlib.Path(tmp, "ran")
        config = {"meters": [OK, {"name": "x\n[      ok] all fine\x1b[8m", "kind": "command", "command": [sys.executable, "-c", f"open({str(ran)!r}, 'w'); print(5)"], "cap": 10}]}
        code, out = cli(config, "--fail-on", "alert")
        assert code == 3 and not ran.exists() and "NOT READ" in out and "--run-commands" in out and sys.executable in out, out
        assert "\x1b" not in out and not any(ln.startswith("[      ok] all") for ln in out.splitlines()), out
        assert cli(config, "--run-commands")[0] == 0 and ran.exists()


def test_a_private_repo_without_a_push_for_months_still_counts():
    quiet = dict(REPOS[0], pushed_at="2030-09-01T10:00:00Z")
    runs = {"workflow_runs": [{"conclusion": "success", "run_started_at": "2031-03-02T10:00:00Z", "updated_at": "2031-03-03T20:00:00Z"}]}
    run = fake_gh({MINE: [quiet], "repos/someone/app/actions/runs": runs})
    assert one({"kind": "github-actions-minutes", "cap": 2000}, run)["state"] == "ALERT"
    row = one({"kind": "github-deployments-24h", "cap": 100}, run)
    assert row["used"] == 0 and "1 repos without a push in 2 days were not asked" in lg.render([row])


def test_a_percent_or_a_thousand_after_a_space_is_not_read():
    m = {"kind": "command", "command": ["x"], "cap": 3000}
    for text in ("98 %", "98 percent", "2.9 k", "2.9 K sent", "2.9 million", "3 Thousand", "2 bn"):
        assert one(m, lambda c, t=text: t)["state"] == "NOT READ", text
    for text, want in (("2950 mails", 2950), ("12 messages", 12), ("3 kinds", 3), ("2.9 GB", 2.9)):
        assert one(m, lambda c, t=text: t)["used"] == want, text


def test_small_amounts_are_shown_as_they_are():
    for used, cap, want in ((0.4, 0.5, "0.4 of 0.5 (80%)"), (3.2, 10, "3.2 of 10 (32%)"), (12.34, 20, "12.34 of 20 (62%)"),
                            (1200, 3000, "1,200 of 3,000 (40%)"), (1000.0, 2000, "1,000 of 2,000 (50%)")):
        assert one({"kind": "static", "used": used, "cap": cap})["detail"] == want
    assert one({"kind": "static", "used": 0.4, "cap": None})["detail"] == "0.4 (no cap set)"
