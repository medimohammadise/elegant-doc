"""Run initial repo sync and MkDocs build. Usage: uv run python sync_and_build.py"""
from pathlib import Path
from src.config.loader import load_config
from src.builder.sync import sync_all_repos
from src.builder.stage import stage_all_repos
from src.builder.build import build_portal

config = load_config()
print(f"Syncing {len(config.enabled_repos())} repo(s)...")
sync_all_repos(config.enabled_repos(), Path(".repos"))

# Debug: show what will be staged
print("\n--- Files found in repos ---")
from src.categoriser.classifier import classify_repo
for repo in config.enabled_repos():
    repo_dir = Path(".repos") / repo.name
    docs_root = repo_dir / repo.docs_path if repo.docs_path != "." else repo_dir
    docs = classify_repo(repo.name, docs_root)
    print(f"\n[{repo.name}] {len(docs)} files:")
    for d in docs:
        print(f"  {d.category.value}/{d.sub_category.value if d.sub_category else '-'}  {d.relative_path}")
print("----------------------------\n")

print("Building portal...")
build_portal(config, Path(".repos"), Path("site"), Path(".portal-state.yaml"))
print("Done — serve with: uv run python -m http.server 8000 --directory site/current")
