"""first_wall.py and meters.py. No network: answers of the providers are made here."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
S = ROOT / "skills" / "cloud-cost-controller-agent" / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, S / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


fw, mt, lg = load("first_wall"), load("meters"), load("limits_guard")
NOW = dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc)


def run(mod, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = mod.main([str(a) for a in args])
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue() + err.getvalue()


def test_twenty_deploys_fill_netlify_with_no_visitor():
    rc, out = run(fw, "--on", "netlify", "--visits", "0", "--deploys", "20")
    assert rc == 1 and "300 of 300 credits" in out and "before the first visitor" in out, out
    rc, out = run(fw, "--on", "netlify", "--visits", "1,000", "--deploys", "10", "--mb", "2", "--requests", "50")
    # 10 x 15 + 2 GB x 20 + 5 x 2 = 200. A visit is 0.05 credits, so 150 credits are 3,000 visits.
    assert rc == 0 and "200 of 300" in out and "3,000 visits a month" in out, out


def test_a_day_cap_takes_the_best_day():
    rc, out = run(fw, "--on", "resend", "--visits", "10", "--mails", "600", "--best-day", "20")
    assert rc == 1 and "120 of 100 emails a day" in out and "600 of 3,000 emails a month" in out, out


def test_guesses_are_named_and_old_caps_too():
    out = run(fw, "--on", "vercel", "--visits", "10")[1]
    assert "GUESSED" in out and "--mb" in out and "READ AGAIN" not in run(fw, "--on", "vercel", "--visits", "10", "--today", "2027-01-15")[1]
    assert "READ AGAIN" in run(fw, "--on", "vercel", "--visits", "10", "--today", "2027-06-01")[1]


def test_scan_prints_names_and_never_values():
    with tempfile.TemporaryDirectory() as tmp:
        assert run(fw, tmp, "--visits", "10")[0] == 2
        pathlib.Path(tmp, ".env").write_text("RESEND_API_KEY=hush-hush\nOTHER=1\n")
        pathlib.Path(tmp, "package.json").write_text("{broken")
        sub = pathlib.Path(tmp, "apps", "web")
        sub.mkdir(parents=True)
        (sub / "wrangler.jsonc").write_text("{}")
        rc, out = run(fw, tmp, "--visits", "10")
        assert rc == 0 and "RESEND_API_KEY in .env" in out and "Cloudflare Workers" in out and "NOT READ  package.json" in out and "hush" not in out, out


def test_config_is_read_by_limits_guard_and_an_empty_number_is_not_zero():
    rc, out = run(fw, "--on", "resend,netlify,github", "--config")
    cfg = json.loads(out)
    assert rc == 0 and {m["cap"] for m in cfg["meters"]} == {300, 100, 3000, 2000}
    rows = lg.check({"meters": [m for m in cfg["meters"] if m["kind"] == "static"]})
    assert rows and all(r["state"] == "NOT READ" for r in rows)


def test_bad_input():
    for args in ([], ["--visits", "5"], ["--on", "nosuch", "--visits", "5"], ["--on", "vercel"], ["--on", "vercel", "--visits", "-3"], ["--on", "vercel", "--visits", "many"], ["/no/such", "--visits", "5"]):
        assert run(fw, *args)[0] == 2, args


def test_every_wall_has_a_sentence_and_a_link():
    for s in fw.load()["services"]:
        assert s["url"].startswith("https://")
        for m in s["meters"]:
            assert m["cap"] > 0 and m["quote"] and m["url"].startswith("https://") and m["at"] in ("STOPS", "BILLS", "NOT SAID") and set(m["uses"]) <= set(fw.drivers(1, fw.GUESS))


def test_meters_add_pages_and_turn_cents_into_dollars():
    os.environ.update(OPENAI_ADMIN_KEY="k", ANTHROPIC_ADMIN_KEY="k", OPENROUTER_API_KEY="k")
    pages = [{"data": [{"results": [{"amount": {"value": 1.5, "currency": "usd"}}]}], "has_more": True, "next_page": "p2"}, {"data": [{"results": []}, {"results": [{"amount": {"value": 2, "currency": "usd"}}]}], "has_more": False}]
    assert mt.openai(NOW, lambda u, h: pages[1 if "page=p2" in u else 0]) == 3.5
    assert mt.anthropic(NOW, lambda u, h: {"data": [{"results": [{"amount": "1234.50"}]}], "has_more": False}) == 12.345
    assert mt.openrouter(NOW, lambda u, h: {"data": {"usage_monthly": 4.2}}) == 4.2


def test_a_meter_that_was_not_read_is_never_zero():
    os.environ.update(OPENAI_ADMIN_KEY="k", ANTHROPIC_ADMIN_KEY="k")
    for bad in ({}, {"data": None}, {"error": "x"}, {"data": [], "has_more": True}, {"data": [{"results": [{"amount": {"value": 1, "currency": "eur"}}]}]}):
        try:
            mt.openai(NOW, lambda u, h: bad)
            raise AssertionError(bad)
        except mt.Stop:
            pass
    os.environ.pop("DATABASE_URL", None)
    assert run(mt, "postgres")[0] == 2 and run(mt)[0] == 2 and run(mt, "x")[0] == 2
    os.environ["DATABASE_URL"] = "postgres://me:hush%21" + chr(64) + "db.example/app"
    try:
        def fake(cmd, env, **k):
            assert "hush" not in " ".join(cmd) and env["PGPASSWORD"] == "hush!" and env["PGDATABASE"] == "app"
            return types.SimpleNamespace(returncode=0, stdout="412.5\n")
        assert mt.postgres(NOW, fake) == 412.5
    finally:
        del os.environ["DATABASE_URL"]


def test_a_key_does_not_follow_a_redirect():
    import http.server
    import threading
    asked = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, self.headers.get("Authorization")))
            self.send_response(302 if self.path == "/a" else 200)
            self.send_header("Location", f"http://localhost:{self.server.server_port}/b")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        mt.get(f"http://127.0.0.1:{s.server_port}/a", {"Authorization": "Bearer x"})
    except mt.Stop as e:
        assert "302" in str(e) and asked == [("/a", "Bearer x")], asked
    else:
        raise AssertionError(asked)
    finally:
        s.shutdown()
        s.server_close()


# Found by running the scripts on ordinary projects, 2 Jan 2027.

def folder(files):
    tmp = tempfile.TemporaryDirectory()
    for name, text in files.items():
        pathlib.Path(tmp.name, name).write_text(text, encoding="utf-8")
    return tmp


def test_packages_on_one_line_of_pyproject_are_found():
    for text in ('dependencies = ["openai>=1", "resend"]', 'dependencies = [\n  "openai>=1", "resend",\n]', "ai = ['openai[x]>=1', 'resend']"):
        with folder({"pyproject.toml": "[project]\nname = 'x'\n" + text + "\n"}) as tmp:
            out = run(fw, tmp, "--visits", "10")[1]
            assert "OpenAI API (openai in pyproject.toml)" in out and "Resend Free" in out, out
    with folder({"pyproject.toml": '[project]\ndescription = "openai helper"\nkeywords = ["openai", "resend"]\n'}) as tmp:
        assert run(fw, tmp, "--visits", "10")[0] == 2


def test_names_with_the_prefix_of_a_frontend_tool_are_found():
    for prefix in ("", "NEXT_PUBLIC_", "VITE_", "PUBLIC_", "EXPO_PUBLIC_", "REACT_APP_", "NUXT_PUBLIC_", "NUXT_", "GATSBY_"):
        with folder({".env": prefix + "SUPABASE_URL=x\n"}) as tmp:
            assert "Supabase Free (SUPABASE_URL" in run(fw, tmp, "--visits", "10")[1], prefix


def test_the_config_stays_json_when_a_file_was_not_read():
    with folder({"package.json": "{broken", "netlify.toml": ""}) as tmp:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            assert fw.main([tmp, "--config"]) == 0
        assert json.loads(out.getvalue())["meters"] and "NOT READ  package.json" in err.getvalue()


def test_an_openai_report_without_a_day_is_not_zero():
    os.environ["OPENAI_ADMIN_KEY"] = "k"
    try:
        mt.openai(NOW, lambda u, h: {"data": [], "has_more": False})
        raise AssertionError("no day in the report came back as 0")
    except mt.Stop:
        pass
    assert mt.openai(NOW, lambda u, h: {"data": [{"results": []}], "has_more": False}) == 0
