# <wtl> project: watchthelight-labs.github.io | file: tests/test_workflows.py | author: watchthelight </wtl>
import os
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:   # the workflow checks need PyYAML
    if os.environ.get("CI"):
        raise
    yaml = None

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def load(name):
    d = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
    d["on"] = d.pop(True, d.get("on"))      # YAML reads the key "on" as True
    return d


@unittest.skipUnless(yaml, "PyYAML not installed")
class Deploy(unittest.TestCase):
    def test_only_the_deploy_job_can_publish(self):
        wf = load("deploy.yml")
        build = wf["jobs"]["build"].get("permissions")
        self.assertIsNotNone(build, "the build job runs pip and fetched content and needs its own permissions")
        self.assertNotIn("id-token", build)
        self.assertNotEqual(build.get("pages"), "write")
        self.assertEqual(build.get("contents"), "read")
        dep = wf["jobs"]["deploy"]["permissions"]
        self.assertEqual(dep.get("pages"), "write")
        self.assertEqual(dep.get("id-token"), "write")

    def test_the_workflow_level_grants_nothing_but_reading(self):
        top = load("deploy.yml")["permissions"]
        self.assertEqual(top, {"contents": "read"})

    def test_the_build_step_gets_the_names_the_guard_looks_for(self):
        """an Actions secret does nothing until a step maps it into the environment"""
        steps = load("deploy.yml")["jobs"]["build"]["steps"]
        build = [s for s in steps if "build.py" in str(s.get("run", ""))]
        self.assertEqual(len(build), 1)
        self.assertEqual(build[0].get("env", {}).get("WTL_PRIVATE_NAMES"), "${{ secrets.WTL_PRIVATE_NAMES }}")

    def test_foreign_code_is_pinned(self):
        """a tag can be moved to other code later; a commit can't, and neither can a wheel with its hash"""
        for f in WF.glob("*.yml"):
            for job in load(f.name)["jobs"].values():
                for step in job["steps"]:
                    if "uses" in step:
                        self.assertRegex(step["uses"], r"^[\w./-]+@[0-9a-f]{40}$", f.name)
                    if "pip install" in str(step.get("run", "")):
                        self.assertIn("--require-hashes", step["run"])

    def test_the_names_reach_no_other_step(self):
        text = (WF / "deploy.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("secrets.WTL_PRIVATE_NAMES"), 1)


def position(steps, text):
    """index of the first step whose command holds text; fails when there is none"""
    for n, s in enumerate(steps):
        if text in str(s.get("run", "")):
            return n
    raise AssertionError(f"no step runs {text}")


GATES = ("tools/lint_text.py", "unittest discover", "build.py", "tools/check_links.py")


@unittest.skipUnless(yaml, "PyYAML not installed")
class Gates(unittest.TestCase):
    """lint, tests, build and link check, in that order, before anything is published; and the same for a pull request"""
    def test_the_build_job_runs_the_gates_in_order_before_it_uploads(self):
        steps = load("deploy.yml")["jobs"]["build"]["steps"]
        at = [position(steps, g) for g in GATES]
        self.assertEqual(at, sorted(at), at)
        upload = [n for n, s in enumerate(steps) if "upload-pages-artifact" in s.get("uses", "")]
        self.assertTrue(upload and upload[0] > at[-1])

    def test_the_deploy_job_waits_for_the_build_job(self):
        wf = load("deploy.yml")["jobs"]
        self.assertEqual(wf["deploy"]["needs"], "build")
        self.assertTrue(any("upload-pages-artifact" in s.get("uses", "") for s in wf["build"]["steps"]))

    def test_the_lint_covers_the_readme_too(self):
        for job in ("build", "check"):
            steps = load("deploy.yml")["jobs"][job]["steps"]
            self.assertIn("README.md", steps[position(steps, "lint_text.py")]["run"])


@unittest.skipUnless(yaml, "PyYAML not installed")
class PullRequests(unittest.TestCase):
    def test_a_pull_request_runs_the_gates_in_order(self):
        wf = load("deploy.yml")
        self.assertIn("pull_request", wf["on"])
        steps = wf["jobs"]["check"]["steps"]
        at = [position(steps, g) for g in GATES]
        self.assertEqual(at, sorted(at), at)

    def test_the_pull_request_job_reads_only_and_has_no_secret(self):
        job = load("deploy.yml")["jobs"]["check"]
        self.assertEqual(job["permissions"], {"contents": "read"})
        self.assertEqual(job["if"], "github.event_name == 'pull_request'")
        text = yaml.safe_dump(job)
        for word in ("secrets.", "WTL_PRIVATE_NAMES", "pages", "id-token", "deploy", "upload"):
            self.assertNotIn(word, text.replace("lint_text", ""), word)

    def test_nothing_else_runs_for_a_pull_request(self):
        jobs = load("deploy.yml")["jobs"]
        for name in ("build", "deploy"):
            self.assertEqual(jobs[name]["if"], "github.event_name != 'pull_request'", name)
        self.assertIn("schedule", jobs["keepalive"]["if"])

    def test_a_pull_request_cannot_replace_a_waiting_deploy(self):
        """runs in one concurrency group replace each other while they wait; a pull request has a group of its own"""
        c = load("deploy.yml")["concurrency"]
        self.assertIn("'pages'", c["group"])
        self.assertTrue(c["group"].startswith("${{ github.event_name == 'pull_request' &&"))
        self.assertEqual(c["cancel-in-progress"], "${{ github.event_name == 'pull_request' }}")


@unittest.skipUnless(yaml, "PyYAML not installed")
class Schedules(unittest.TestCase):
    def test_a_repo_with_a_schedule_keeps_itself_active(self):
        scheduled = [f.name for f in WF.glob("*.yml") if "schedule" in load(f.name)["on"]]
        self.assertTrue(scheduled)
        for name in scheduled:
            jobs = load(name)["jobs"]
            keep = [j for j in jobs.values() if any("tools/keepalive.py" in str(s.get("run", "")) for s in j["steps"])]
            self.assertTrue(keep, f"{name}: no job runs tools/keepalive.py")
            self.assertEqual(keep[0].get("permissions", {}).get("contents"), "write")
            self.assertIn("schedule", str(keep[0].get("if", "")))


if __name__ == "__main__":
    unittest.main()
