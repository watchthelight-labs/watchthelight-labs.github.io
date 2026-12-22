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
