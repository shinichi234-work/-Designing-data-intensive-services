import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectFilesTest(unittest.TestCase):
    def test_dockerfile_uses_builder_and_non_root_user(self):
        content = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("AS builder", content)
        self.assertIn("USER 10001", content)

    def test_kubernetes_has_required_resources(self):
        expected = {
            "namespace.yaml",
            "postgres-secret.yaml",
            "postgres.yaml",
            "catalog-config.yaml",
            "catalog-deployment.yaml",
            "catalog-service.yaml",
            "catalog-ingress.yaml",
            "catalog-hpa.yaml",
        }
        actual = {path.name for path in (ROOT / "kubernetes").glob("*.yaml")}
        self.assertTrue(expected <= actual)

    def test_helm_chart_has_required_templates(self):
        templates = ROOT / "helm" / "catalog" / "templates"
        expected = {
            "deployment.yaml",
            "service.yaml",
            "ingress.yaml",
            "hpa.yaml",
        }
        actual = {path.name for path in templates.glob("*.yaml")}
        self.assertTrue(expected <= actual)


if __name__ == "__main__":
    unittest.main()
