"""Check checkout component documentation against the actual exact wheel and Python definitions."""
import ast
import json
from pathlib import Path
import unittest

from tools.build_linux_devkit import FILES

ROOT = Path(__file__).resolve().parents[1]


class InternalComponentTests(unittest.TestCase):
    def test_internal_components_and_exact_distribution_are_distinct(self):
        catalog = json.loads((ROOT / "state/internal_scientific_components.json").read_bytes())
        self.assertEqual((catalog["schema"], catalog["revision"]), ("ASC-INTERNAL-SCIENCE-1", 1))
        self.assertIs(catalog["ordinary_dispatch"], False)
        self.assertIs(catalog["production_enabled"], False)
        exact = catalog["exact_sdk"]
        self.assertIn(exact["registry"], FILES)
        registry = json.loads((ROOT / exact["registry"]).read_bytes())
        ids = registry["capability_revisions"]
        additional = registry["additional_capability_revisions"]
        self.assertEqual((len(ids), len(ids) + sum(map(len, additional.values()))),
                         (exact["operation_ids"], exact["revision_contracts"]))
        self.assertEqual((exact["operation_ids"], exact["revision_contracts"]), (20, 21))

        rows = catalog["components"]
        self.assertEqual(len(rows), len({row["id"] for row in rows}))
        self.assertEqual({row["id"] for row in rows}, {"thermal.problem", "thermal.control_volume",
                         "statistics.elliptical", "statistics.elliptical_sampling", "arrays.si", "arrays.statistical"})
        for row in rows:
            with self.subTest(component=row["id"]):
                self.assertNotIn(row["module"], FILES)
                self.assertTrue((ROOT / row["guide"]).is_file())
                self.assertIn(row["dependency"], catalog["dependencies"])
                tree = ast.parse((ROOT / row["module"]).read_text(encoding="utf-8"))
                functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
                self.assertLessEqual(set(row["functions"]), functions)
                classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
                self.assertLessEqual(set(row.get("classes", [])), classes)
                self.assertTrue(all(row[key] for key in ("input", "output", "refusals")))

    def test_catalogue_matches_fixed_numerical_dependencies(self):
        catalog = json.loads((ROOT / "state/internal_scientific_components.json").read_bytes())
        profile = catalog["dependencies"]["native_linear_algebra"]
        pins = (ROOT / profile["requirements"]).read_text(encoding="utf-8").splitlines()
        for name in ("numpy", "scipy"):
            self.assertTrue(any(line.startswith(f"{name}=={profile[name]} --hash=sha256:") for line in pins))
