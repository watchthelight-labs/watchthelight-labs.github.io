# <wtl> project: watchthelight-labs.github.io | file: tests/test_workflows.py | author: watchthelight </wtl>
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:   # the workflow checks need PyYAML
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


if __name__ == "__main__":
    unittest.main()
