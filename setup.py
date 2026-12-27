from __future__ import annotations

from pathlib import Path
import re
import shutil

from setuptools import setup
from setuptools.command.build_py import build_py


def require_web_assets(source):
    """Do not distribute a wheel after a source-only export or incomplete UI build."""
    for app in ("workbench", "support_assistant", "simulation_console", "expert_studio"):
        root = source / "views" / "theraskill" / app / "dist"
        entry = root / "index.html"
        html = entry.read_text(encoding="utf-8") if entry.is_file() else ""
        assets = re.findall(r"""(?:src|href)=["'][^"']*?/?(assets/[^"']+)["']""", html)
        if (not any(a.endswith(".js") for a in assets)
                or not any(a.endswith(".css") for a in assets)
                or any(not (root / a).is_file() or not (root / a).stat().st_size for a in assets)):
            raise RuntimeError(
                f"Missing web build for {app}. Run 'npm ci' and 'npm run build' before packaging."
            )


class BuildBusinessAssets(build_py):
    """Ship required business resources without host tools, data or secrets."""

    def run(self):
        source = Path(__file__).resolve().parent
        if not self.editable_mode:
            require_web_assets(source)
        super().run()
        destination = Path(self.build_lib) / "theraskill_agent" / "_resources"
        if destination.exists():
            shutil.rmtree(destination)
        patterns = (
            "configs/**/*.yaml", "configs/theraskill/supervision_core*.json", "configs/theraskill/evaluations/*.json", "prompts/**/*.md",
            "scripts/Simulation/*.py", "scripts/AdvancedRetrieval/*.py",
            "scripts/AgentSkill/*.py", "scripts/_common/*.py",
            "extraction/scripts/**/*.py", "extraction/prompts/**/*.md",
            "extraction/configs/*.yaml", "extraction/examples/*.jsonl",
            "views/theraskill/*/dist/**/*", "examples/knowledge/*", "releases/catalog.json", "schemas/*.json",
        )
        for pattern in patterns:
            for path in sorted(source.glob(pattern)):
                if path.is_symlink() or not path.is_file():
                    continue
                if path.relative_to(source).as_posix() == "configs/theraskill/providers.local.yaml":
                    continue
                if path.name.startswith("run_hermes_") or path.name == "run_h6_runtime_pilot.py":
                    continue
                target = destination / path.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)

# All runtime metadata lives in pyproject.toml. Keep this compatibility shim
# for older build frontends, but do not copy the legacy Hermes skill library
# into every TheraSkillAgent installation.
setup(cmdclass={"build_py": BuildBusinessAssets})
